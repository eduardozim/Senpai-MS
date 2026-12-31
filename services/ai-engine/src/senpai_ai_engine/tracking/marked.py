"""Acompanhamento dos dois lutadores marcados por uma pessoa (F09 entrega 3, #310 e #312; LO1, LO2, LP1 e LP2).

Só para o laboratório de IA. A análise de lutas continua com ``combatant.CombatantTracker``, que escolhe os lutadores
sozinho; aqui uma pessoa diz quem são, e o acompanhamento só segue essas duas pessoas pelos quadros.

- **Como segue:** pela posição dos pontos do corpo. De um quadro para o outro, o mesmo corpo quase não muda de lugar.
  O deslocamento comum às outras pessoas é descontado, porque a câmera pode se mover.
- **Os dois juntos:** a escolha é conjunta, e a mesma pessoa nunca vale pelos dois lutadores, nem quando o modelo a
  devolve duas vezes.
- **Quem já estava ali não vira o lutador:** todas as pessoas são ligadas de um quadro para o outro. Se o lutador some
  atrás do árbitro, o árbitro, que já era visto, não pode ficar no lugar dele.
- **Perdido:** sem achar o lutador por mais de ``MAX_GAP_MS``, ele é dado como perdido. Nenhum ponto é inventado: nos
  quadros sem o lutador, o resultado é ``None``.
- **Encoberto:** a pessoa diz que o lutador está em cena, mas atrás de alguém. O outro continua a ser seguido, e
  ``candidate`` aponta quem apareceu perto dele e pode ser o encoberto. Quem decide é a pessoa.
- **Dúvida:** quando outra pessoa caberia quase tão bem no lugar do lutador, o quadro sai marcado. Pode ter havido troca.

As constantes são do acompanhamento, medidas em alturas do corpo. Nenhuma é regra de Kendo nem limiar de golpe.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from statistics import median

from senpai_schemas import Person, PoseFrame

# Ponto usado na comparação, com a mesma confiança mínima do adaptador do legado.
MIN_CONF = 0.20
MIN_COMMON_POINTS = 5
# Distância aceita, em alturas do corpo, entre a posição prevista e a pessoa.
GATE = 0.25
GATE_PER_SECOND = 1.0
GATE_MAX = 0.60
# Duas detecções tão próximas são a mesma pessoa.
DUPLICATE = 0.06
# Folga entre a melhor escolha e a alternativa, abaixo da qual há dúvida.
DOUBT_MARGIN = 0.10
MAX_GAP_MS = 500.0
VELOCITY_MEMORY = 0.5
# Quanto pesa a diferença de tamanho do tronco, e a parte dele que muda a cada quadro.
SIZE_WEIGHT = 0.50
SIZE_MEMORY = 0.02
# Depois de sumir, o lutador volta como alguém novo: aí o tamanho pesa mais, e a volta demorada ou de outro tamanho
# sai marcada como dúvida.
RETURN_SIZE_WEIGHT = 1.0
RETURN_GAP_MS = 200.0
RETURN_SIZE = 0.25
# Quem pode ser o lutador encoberto: alguém novo, visto por este tempo, perto do outro lutador, com os pés na mesma
# parte do piso e de altura parecida. É o que deixa de fora a plateia e a mesa.
CANDIDATE_MS = 200.0
CANDIDATE_REACH = 2.5
CANDIDATE_FLOOR = 0.25
CANDIDATE_SIZE = 0.35
# Quem não é o encoberto e some por até este tempo continua conhecido ao voltar para o mesmo lugar.
KNOWN_MEMORY_MS = 2000.0

Points = dict[int, tuple[float, float]]


def _points(person: Person, aspect: float) -> Points:
    """Pontos confiáveis, com o x na mesma unidade do y (altura da imagem)."""
    return {i: (kp.x * aspect, kp.y) for i, kp in enumerate(person.keypoints) if kp.conf >= MIN_CONF}


def _height(person: Person) -> float:
    return max(person.bbox[3] - person.bbox[1], 1e-6)


def _torso(points: Points) -> float | None:
    """Do meio dos ombros ao meio dos quadris: muda pouco com a postura, e diz a que distância a pessoa está."""
    if not {5, 6, 11, 12} <= points.keys():
        return None
    dx = points[5][0] + points[6][0] - points[11][0] - points[12][0]
    dy = points[5][1] + points[6][1] - points[11][1] - points[12][1]
    return math.hypot(dx, dy) / 2 or None


def _distance(a: Points, b: Points, dx: float = 0.0, dy: float = 0.0) -> float | None:
    """Mediana das distâncias entre os pontos que os dois têm, com ``a`` deslocado."""
    common = a.keys() & b.keys()
    if len(common) < MIN_COMMON_POINTS:
        return None
    return median(math.hypot(a[i][0] + dx - b[i][0], a[i][1] + dy - b[i][1]) for i in common)


def _shift(a: Points, b: Points) -> tuple[float, float]:
    common = a.keys() & b.keys()
    return median(b[i][0] - a[i][0] for i in common), median(b[i][1] - a[i][1] for i in common)


def _size(a: float | None, b: float | None) -> float:
    return 0.0 if a is None or b is None else abs(math.log(b / a))


def _same(a: Points, b: Points, height: float) -> bool:
    d = _distance(a, b)
    return d is not None and d <= DUPLICATE * height


def _moved(person: _Seen, camera: tuple[float, float]) -> _Seen:
    points = {i: (x + camera[0], y + camera[1]) for i, (x, y) in person.points.items()}
    return replace(person, points=points)


@dataclass
class _Seen:
    """Uma pessoa do quadro anterior: ``track`` é o mesmo enquanto ela é vista sem interrupção."""

    points: Points
    height: float
    torso: float | None
    track: int
    since_ms: float


@dataclass
class _Fighter:
    points: Points
    height: float
    seen_ms: float
    torso: float | None
    track: int
    vx: float = 0.0  # alturas da imagem por segundo, já sem o movimento da câmera
    vy: float = 0.0
    # Movimento da câmera desde a última vez em que foi visto.
    camera_x: float = 0.0
    camera_y: float = 0.0


@dataclass(frozen=True)
class FollowedFrame:
    """Posição de cada lutador em ``frame.persons`` (``None`` sem ele), e se pode ter havido troca."""

    persons: tuple[int | None, int | None]
    doubt: tuple[bool, bool]


@dataclass
class MarkedTracker:
    """Segue os dois lutadores a partir de um quadro marcado. Use ``start`` e, depois, ``follow`` em cada quadro."""

    _fighters: list[_Fighter | None] = field(default_factory=lambda: [None, None])
    _previous: list[_Seen] = field(default_factory=list)
    _tracks: int = 0
    _covered: tuple[bool, bool] = (False, False)
    # Quem não é o encoberto e saiu de vista: a posição, já com o movimento da câmera, e quando foi visto.
    _gone: list[tuple[_Seen, float]] = field(default_factory=list)
    _candidate: int | None = None
    _pending: bool = False

    def start(
        self,
        frame: PoseFrame,
        persons: tuple[int | None, int | None],
        covered: tuple[bool, bool] = (False, False),
    ) -> None:
        """``covered``: o lutador sem pessoa em ``persons`` está em cena, encoberto. Ninguém deste quadro é ele."""
        self._previous = [
            self._new(points, _height(p), frame.timestamp_ms)
            for p, points in ((p, _points(p, frame.width / frame.height)) for p in frame.persons)
        ]
        self._fighters = [None if i is None else self._fighter(self._previous[i], frame.timestamp_ms) for i in persons]
        marked = [self._previous[i] for i in persons if i is not None]
        for other in self._previous:
            # Quem está no quadro marcado e não é um dos lutadores já estava ali.
            if not any(_same(other.points, m.points, max(other.height, m.height)) for m in marked):
                other.since_ms = -math.inf
        for m in marked:
            # Vistos juntos nesta marca: se um some já no quadro seguinte, o outro também não serve para ele.
            m.since_ms = math.nextafter(frame.timestamp_ms, -math.inf)
        self._covered = covered
        self._gone = []
        self._candidate, self._pending = None, False

    @property
    def candidate(self) -> int | None:
        """Quem, no último quadro, pode ser o lutador encoberto."""
        return self._candidate

    @property
    def pending(self) -> bool:
        """Se há alguém que ainda pode virar ``candidate``: recomeçar deste quadro o deixaria de fora."""
        return self._pending

    def lost(self, now_ms: float) -> tuple[bool, bool]:
        """Quem está perdido em ``now_ms``. Quem nunca foi marcado não conta como perdido."""
        a, b = (f is not None and now_ms - f.seen_ms > MAX_GAP_MS for f in self._fighters)
        return a, b

    def follow(self, frame: PoseFrame) -> FollowedFrame:
        aspect = frame.width / frame.height
        now = frame.timestamp_ms
        points = [_points(p, aspect) for p in frame.persons]
        heights = [_height(p) for p in frame.persons]
        camera = self._camera(points)
        seen = self._link(points, heights, now, camera)
        costs = [self._costs(fighter, seen, now, camera) for fighter in self._fighters]
        gates = [
            0.0 if f is None else min(GATE + GATE_PER_SECOND * (now - f.seen_ms) / 1000.0, GATE_MAX)
            for f in self._fighters
        ]
        chosen, doubt = self._choose(costs, gates, points, heights)
        for k, (fighter, index) in enumerate(zip(self._fighters, chosen, strict=True)):
            if fighter is None:
                continue
            if index is None:
                fighter.camera_x += camera[0]
                fighter.camera_y += camera[1]
                continue
            person = seen[index]
            doubt[k] |= person.track != fighter.track and (
                now - fighter.seen_ms > RETURN_GAP_MS or _size(fighter.torso, person.torso) > RETURN_SIZE
            )
            self._update(fighter, person, now, camera)
            for other in seen:
                # A outra detecção da mesma pessoa pode ser a que sobra no próximo quadro. A própria pessoa continua com o
                # instante em que foi vista: como recém-chegada, ela serviria também para o lutador que sumiu.
                if other is not person and _same(other.points, person.points, max(other.height, person.height)):
                    other.since_ms = now
        if any(self._covered):
            feet = [p.bbox[3] for p in frame.persons]
            self._look_for_covered(seen, feet, chosen[self._covered.index(False)], now, camera)
        self._previous = seen
        return FollowedFrame(chosen, (doubt[0], doubt[1]))

    # --- Auxiliares ---------------------------------------------------------------------------

    def _look_for_covered(
        self,
        seen: Sequence[_Seen],
        feet: Sequence[float],
        other: int | None,
        now: float,
        camera: tuple[float, float],
    ) -> None:
        """Procura quem apareceu depois da marca, perto do lutador que está sendo seguido."""
        fighter = self._fighters[self._covered.index(False)]
        known = {p.track for p in seen}
        gone = [(_moved(p, camera), at) for p, at in self._gone if now - at <= KNOWN_MEMORY_MS]
        gone += [
            (_moved(p, camera), now)
            for p in self._previous
            if p.track not in known and p.since_ms == -math.inf
        ]
        before = {p.track for p in self._previous}
        for person in seen:
            if person.track in before:
                continue
            for k, (old, _) in enumerate(gone):
                d = _distance(old.points, person.points)
                if d is not None and d <= GATE * old.height and _size(old.torso, person.torso) <= RETURN_SIZE:
                    person.since_ms = -math.inf
                    del gone[k]
                    break
        self._gone = gone
        self._candidate, self._pending = None, False
        if fighter is None or other is None:
            return
        near = []
        for i, person in enumerate(seen):
            if i == other or person.since_ms == -math.inf or _same(person.points, seen[other].points, fighter.height):
                continue
            d = _distance(seen[other].points, person.points)
            floor = abs(feet[i] - feet[other]) / seen[other].height
            size = _size(seen[other].height, person.height)
            if (
                d is not None
                and d <= CANDIDATE_REACH * fighter.height
                and floor <= CANDIDATE_FLOOR
                and size <= CANDIDATE_SIZE
            ):
                near.append((floor + size, i, now - person.since_ms >= CANDIDATE_MS))
        self._pending = bool(near)
        self._candidate = min(((d, i) for d, i, seen_enough in near if seen_enough), default=(0.0, None))[1]

    def _new(self, points: Points, height: float, now: float) -> _Seen:
        self._tracks += 1
        return _Seen(points, height, _torso(points), self._tracks, now)

    @staticmethod
    def _fighter(seen: _Seen, now: float) -> _Fighter:
        return _Fighter(seen.points, seen.height, now, seen.torso, seen.track)

    def _camera(self, points: Sequence[Points]) -> tuple[float, float]:
        """Deslocamento mediano das pessoas entre os dois quadros; zero com menos de três delas."""
        shifts = []
        for before in self._previous:
            distances = ((_distance(before.points, p), p) for p in points)
            near = [(d, p) for d, p in distances if d is not None and d <= GATE * before.height]
            if near:
                shifts.append(_shift(before.points, min(near, key=lambda item: item[0])[1]))
        if len(shifts) < 3:
            return 0.0, 0.0
        return median(s[0] for s in shifts), median(s[1] for s in shifts)

    def _link(
        self, points: Sequence[Points], heights: Sequence[float], now: float, camera: tuple[float, float]
    ) -> list[_Seen]:
        """Liga cada pessoa à do quadro anterior, da ligação mais curta para a mais longa; sem par, é alguém novo."""
        pairs = []
        for k, before in enumerate(self._previous):
            for i, p in enumerate(points):
                d = _distance(before.points, p, *camera)
                if d is not None:
                    cost = d / before.height + SIZE_WEIGHT * _size(before.torso, _torso(p))
                    if cost <= GATE:
                        pairs.append((cost, k, i))
        linked: dict[int, _Seen] = {}
        used: set[int] = set()
        for _, k, i in sorted(pairs):
            if k not in used and i not in linked:
                used.add(k)
                before = self._previous[k]
                linked[i] = _Seen(points[i], heights[i], _torso(points[i]), before.track, before.since_ms)
        return [linked.get(i) or self._new(p, heights[i], now) for i, p in enumerate(points)]

    @staticmethod
    def _costs(fighter: _Fighter | None, seen: Sequence[_Seen], now: float, camera: tuple[float, float]) -> list[float]:
        if fighter is None:
            return [math.inf] * len(seen)
        dt = (now - fighter.seen_ms) / 1000.0
        cx, cy = fighter.camera_x + camera[0], fighter.camera_y + camera[1]
        costs = []
        for person in seen:
            # Quem golpeia para de repente: vale a menor entre a posição prevista e a última.
            moving = _distance(fighter.points, person.points, cx + fighter.vx * dt, cy + fighter.vy * dt)
            still = _distance(fighter.points, person.points, cx, cy)
            already_there = person.track != fighter.track and person.since_ms < fighter.seen_ms
            if moving is None or still is None or already_there:
                costs.append(math.inf)
            else:
                weight = SIZE_WEIGHT if person.track == fighter.track else RETURN_SIZE_WEIGHT
                costs.append(min(moving, still) / fighter.height + weight * _size(fighter.torso, person.torso))
        return costs

    @staticmethod
    def _choose(
        costs: Sequence[Sequence[float]], gates: Sequence[float], points: Sequence[Points], heights: Sequence[float]
    ) -> tuple[tuple[int | None, int | None], list[bool]]:
        """O par de menor custo total; ficar sem o lutador custa o limite dele."""
        options = [
            [(None, gates[k]), *((i, c) for i, c in enumerate(costs[k]) if c <= gates[k])] for k in range(2)
        ]

        def same(i: int | None, j: int | None) -> bool:
            if i is None or j is None:
                return False
            return i == j or _same(points[i], points[j], max(heights[i], heights[j]))

        pairs = sorted(
            (
                (ca + cb, i, j)
                for i, ca in options[0]
                for j, cb in options[1]
                if not same(i, j)
            ),
            key=lambda item: item[0],
        )
        total, a, b = pairs[0]
        doubt = [False, False]
        for other, i, j in pairs[1:]:
            if other - total > DOUBT_MARGIN:
                break
            doubt[0] |= i is not None and a is not None and not same(i, a)
            doubt[1] |= j is not None and b is not None and not same(j, b)
        return (a, b), doubt

    @staticmethod
    def _update(fighter: _Fighter, seen: _Seen, now: float, camera: tuple[float, float]) -> None:
        dt = (now - fighter.seen_ms) / 1000.0
        dx, dy = _shift(fighter.points, seen.points)
        vx = (dx - fighter.camera_x - camera[0]) / dt
        vy = (dy - fighter.camera_y - camera[1]) / dt
        fighter.vx += (vx - fighter.vx) * VELOCITY_MEMORY
        fighter.vy += (vy - fighter.vy) * VELOCITY_MEMORY
        fighter.points = seen.points
        fighter.height += (seen.height - fighter.height) * VELOCITY_MEMORY
        if seen.torso is not None:
            before = fighter.torso
            fighter.torso = seen.torso if before is None else before + (seen.torso - before) * SIZE_MEMORY
        fighter.track = seen.track
        fighter.seen_ms = now
        fighter.camera_x = fighter.camera_y = 0.0
