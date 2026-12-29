import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { confirmacaoValida, hojeEmSaoPaulo, resumir, type Licenca, type Manifesto } from "../src/laboratorio";
import pt from "../src/locales/pt-BR/sistema.json";
import { BUSCA_VAZIA, montarSistema, PERFIL, problema } from "./apoio";

const LAB = "/api/v1/admin/laboratorio";
const ADMIN = { status: 200, corpo: { ...PERFIL, administrador: true } };
const F = "10000000-0000-0000-0000-00000000000f";
const L = "20000000-0000-0000-0000-00000000000a";
const V = "30000000-0000-0000-0000-00000000000b";
const ID = "ficticio001";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

const fonte = (extra: Record<string, unknown> = {}) => ({
  id: F,
  tipo: "propria",
  nome: "Lutas",
  endereco: null,
  criada_em: "2026-12-27T12:00:00Z",
  ...extra,
});
const licenca = (extra: Record<string, unknown> = {}) => ({
  id: L,
  fonte_id: F,
  permite_treino: true,
  permite_comercial: true,
  vale_de: "2026-01-01",
  vale_ate: null,
  sem_menores: true,
  filmados_autorizaram: true,
  referencia: "pasta Licenças, item 3",
  criada_em: "2026-12-27T12:00:00Z",
  retirada_em: null,
  ...extra,
});
const video = (extra: Record<string, unknown> = {}) => ({
  id: V,
  fonte_id: F,
  licenca_id: L,
  sha256: "ab".repeat(32),
  tamanho_bytes: 3 * 1024 ** 2,
  youtube_id: ID,
  finalidade: "treino",
  criado_em: "2026-12-27T12:00:00Z",
  liberado_em: null,
  retirado_em: null,
  pode_treinar: true,
  motivos: [],
  pode_extrair: true,
  nao_serve: null,
  nao_serve_em: null,
  extracao: null,
  ...extra,
});
const item = (motivos: string[]) => ({
  codigo: V,
  sha256: "ab".repeat(32),
  origem: "youtube",
  licenca: L,
  finalidade: "treino",
  pode_treinar: motivos.length === 0,
  motivos,
  descarte: "depois da revisão dos golpes",
});
const manifesto = (...videos: string[][]) => ({
  versao: "manifesto-laboratorio.v1",
  gerado_em: "2026-12-27T12:00:00Z",
  videos: videos.map(item),
});

describe("laboratório: regras da tela", () => {
  it("o dia é o de São Paulo", () => {
    expect(hojeEmSaoPaulo(new Date("2026-12-28T02:59:00Z"))).toBe("2026-12-27");
    expect(hojeEmSaoPaulo(new Date("2026-12-28T03:00:00Z"))).toBe("2026-12-28");
  });

  it.each([
    [{}, true],
    [{ vale_ate: "2026-12-28" }, true],
    [{ vale_de: "2026-12-29" }, false],
    [{ vale_ate: "2026-12-27" }, false],
    [{ retirada_em: "2026-12-28T10:00:00Z" }, false],
    [{ permite_treino: false }, false],
    [{ permite_comercial: false }, false],
    [{ sem_menores: false }, false],
    [{ filmados_autorizaram: false }, false],
  ])("a confirmação com %j vale: %s", (extra, vale) => {
    expect(confirmacaoValida([licenca(extra) as Licenca], "2026-12-28") !== undefined).toBe(vale);
  });

  it("resume os motivos, do mais comum ao menos comum", () => {
    const dados = manifesto([], ["sem-licenca"], ["video-retirado", "sem-licenca"]) as Manifesto;
    expect(resumir(dados)).toEqual({
      total: 3,
      podem: 1,
      motivos: [
        ["sem-licenca", 2],
        ["video-retirado", 1],
      ],
    });
  });
});

describe("laboratório: acesso e página inicial", () => {
  const rotas = {
    ...BUSCA_VAZIA,
    "GET /api/v1/me": ADMIN,
    [`GET ${LAB}/fontes`]: ok([]),
    [`GET ${LAB}/manifesto`]: ok(manifesto()),
    [`GET ${LAB}/videos`]: ok([]),
  };

  it("o administrador abre pelo menu", async () => {
    const { roteador } = await montarSistema(rotas);
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Treinamento do Modelo" }));
    await usuario.click(screen.getByRole("link", { name: "Treinamento de IA" }));
    expect(await screen.findByRole("button", { name: "Escolher a pasta" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText("Nenhum vídeo registrado.")).toHaveLength(2);
    });
    expect(screen.queryByRole("heading", { name: "Pastas confirmadas" })).toBeNull();
    expect(roteador.state.location.pathname).toBe("/admin/laboratorio");
  });

  it.each(["/admin/laboratorio"])(
    "quem não é administrador vê sem acesso em %s, sem chamar a API",
    async (endereco) => {
      const { chamadas } = await montarSistema(
        { "GET /api/v1/me": { status: 200, corpo: PERFIL } },
        { historico: [endereco] },
      );
      expect(await screen.findByRole("heading", { name: "Sem acesso ao treinamento de IA" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Treinamento do Modelo" })).toBeNull();
      expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
    },
  );

  it("mostra o resumo e baixa o manifesto atual", async () => {
    const usuario = userEvent.setup();
    let baixado: Blob | null = null;
    URL.createObjectURL = vi.fn((blob: Blob) => {
      baixado = blob;
      return "blob:manifesto";
    });
    URL.revokeObjectURL = vi.fn();
    let nome = "";
    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      nome = this.download;
    });
    const novo = manifesto([], [], ["sem-licenca"]);
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/manifesto`]: [
          ok(manifesto([], ["sem-licenca"])),
          problema(503, "banco-nao-configurado"),
          ok(novo),
        ],
      },
      { historico: ["/admin/laboratorio"] },
    );
    expect(await screen.findByText("Podem treinar: 1 de 2")).toBeInTheDocument();
    expect(screen.getByText("Falta confirmar que o vídeo pode treinar. Vídeos: 1.")).toBeInTheDocument();
    const botao = screen.getByRole("button", { name: "Baixar o manifesto" });
    await usuario.click(botao);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(clique).not.toHaveBeenCalled();
    await usuario.click(botao);
    await waitFor(() => {
      expect(nome).toBe("senpai-manifesto-laboratorio-2026-12-27.json");
    });
    expect(JSON.parse(await (baixado as unknown as Blob).text())).toEqual(novo);
    clique.mockRestore();
  });
});

describe("laboratório: pastas confirmadas e vídeos", () => {
  const rotas = {
    ...BUSCA_VAZIA,
    "GET /api/v1/me": ADMIN,
    [`GET ${LAB}/fontes`]: ok([fonte()]),
    [`GET ${LAB}/fontes/${F}/licencas`]: ok([licenca()]),
    [`GET ${LAB}/manifesto`]: ok(manifesto()),
    [`GET ${LAB}/videos`]: ok([]),
  };
  const historico = ["/admin/laboratorio"];

  it("apaga a pasta que nunca teve vídeo; com vídeos, explica por que não dá", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [ok([fonte()]), ok([])],
        [`DELETE ${LAB}/fontes/${F}`]: [problema(409, "fonte-com-videos"), { status: 204 }],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Apagar" }));
    const dialogo = within(screen.getByRole("dialog", { name: 'Apagar "Lutas"?', hidden: true }));
    expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(false);
    const confirmar = dialogo.getByRole("button", { name: "Apagar", hidden: true });
    await usuario.click(confirmar);
    expect(await dialogo.findByText(/^Já houve vídeos registrados desta pasta/)).toBeInTheDocument();
    await usuario.click(confirmar);
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Pastas confirmadas" })).toBeNull();
    });
  });

  it("retira a confirmação depois de avisar o efeito", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes/${F}/licencas`]: [ok([licenca()]), ok([licenca({ retirada_em: "2026-12-28T10:00:00Z" })])],
        [`POST ${LAB}/licencas/${L}/retirar`]: ok(licenca()),
      },
      { historico },
    );
    expect(await screen.findByText(/^Confirmada em/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Retirar a confirmação" }));
    const dialogo = screen.getByRole("dialog", { name: 'Retirar a confirmação da pasta "Lutas"?' });
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false);
    await usuario.click(within(dialogo).getByRole("button", { name: "Retirar a confirmação" }));
    expect(await screen.findByText("Sem confirmação: os vídeos dela não treinam.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retirar a confirmação" })).toBeNull();
  });

  it("cada parte falha e recarrega sozinha", async () => {
    const usuario = userEvent.setup();
    const falha = problema(503, "banco-nao-configurado");
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [falha, ok([fonte()])],
        [`GET ${LAB}/fontes/${F}/licencas`]: [falha, ok([licenca()])],
        [`GET ${LAB}/videos`]: [falha, ok([])],
        [`GET ${LAB}/manifesto`]: [falha, ok(manifesto())],
      },
      { historico },
    );
    for (const secao of ["Vídeos", "Resumo"]) {
      const regiao = await screen.findByRole("region", { name: secao });
      await usuario.click(await within(regiao).findByRole("button", { name: "Tentar de novo" }));
      expect(await within(regiao).findByText("Nenhum vídeo registrado.")).toBeInTheDocument();
    }
    const pastas = await screen.findByRole("region", { name: "Pastas confirmadas" });
    await usuario.click(await within(pastas).findByRole("button", { name: "Tentar de novo" }));
    expect(await within(pastas).findByText("Lutas")).toBeInTheDocument();
    await usuario.click(await within(pastas).findByRole("button", { name: "Tentar de novo" }));
    expect(await within(pastas).findByText(/^Confirmada em/)).toBeInTheDocument();
  });

  const extracao = (extra: Record<string, unknown> = {}) => ({
    id: "40000000-0000-0000-0000-00000000000c",
    video_id: V,
    situacao: "aberta",
    recusa: null,
    duracao_ms: 180_000,
    pedacos: 1,
    bytes: 10,
    quadros: 1800,
    quadros_com_pessoa: 1790,
    quadros_com_duas: 1500,
    ultimo_quadro: 1799,
    inicio_ms: 0,
    fim_ms: 60_000,
    fps: 29.97,
    maior_intervalo_ms: 66,
    modelo_sha256: null,
    execucao: "webgpu",
    ...extra,
  });

  it("mostra as medidas da extração só como números, e cancela a que está aberta", async () => {
    const usuario = userEvent.setup();
    const aberta = extracao();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: [
          ok([video({ extracao: aberta })]),
          ok([video({ extracao: extracao({ situacao: "cancelada" }) })]),
        ],
        [`POST ${LAB}/extracoes/${aberta.id}/cancelar`]: ok(aberta),
      },
      { historico },
    );
    expect(await screen.findByText("Quadros por segundo: 30,0")).toBeInTheDocument();
    expect(screen.getByText("Maior intervalo entre dois quadros: 0,07 s")).toBeInTheDocument();
    expect(screen.getByText("Quadros com duas pessoas ou mais: 1500 de 1800")).toBeInTheDocument();
    expect(screen.getByText("Lido até 1,0 de 3,0 min.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Cancelar a extração" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancelar a extração" }));
    expect(await screen.findByText("Poses: extração cancelada.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST")).toHaveLength(1);
  });

  it("diz por que as poses foram recusadas", async () => {
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: ok([
          video({ extracao: extracao({ situacao: "recusada", recusa: "sem-pessoas" }) }),
          video({
            id: "outro",
            extracao: extracao({ duracao_ms: null, fps: null, quadros: 0, maior_intervalo_ms: null }),
          }),
        ]),
      },
      { historico },
    );
    expect(await screen.findByText("Ninguém foi encontrado no vídeo.")).toBeInTheDocument();
    expect(screen.getByText("Lido até 1,0 min.")).toBeInTheDocument();
  });

  it("todo motivo do contrato tem texto e aparece no vídeo", async () => {
    const motivos = Object.keys(pt.laboratorio.motivos);
    expect(motivos).toHaveLength(12);
    await montarSistema(
      { ...rotas, [`GET ${LAB}/videos`]: ok([video({ pode_treinar: false, motivos })]) },
      { historico },
    );
    expect(await screen.findByText("Não pode treinar")).toBeInTheDocument();
    for (const texto of Object.values(pt.laboratorio.motivos)) {
      expect(screen.getByText(texto)).toBeInTheDocument();
    }
  });

  it("libera o vídeo da lista antiga e retira o vídeo, com confirmação", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: [
          ok([video({ pode_treinar: false, motivos: ["bloqueado-no-legado"] })]),
          ok([video({ liberado_em: "2026-12-27T13:00:00Z" })]),
          ok([
            video({
              youtube_id: null,
              retirado_em: "2026-12-27T14:00:00Z",
              pode_treinar: false,
              motivos: ["video-retirado"],
            }),
          ]),
        ],
        [`POST ${LAB}/videos/${V}/liberar`]: ok(video()),
        [`POST ${LAB}/videos/${V}/retirar`]: ok(video()),
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Confirmar a licença deste vídeo" }));
    await usuario.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Confirmar a licença deste vídeo" }),
    );
    expect(await screen.findByText("Pode treinar")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmar a licença deste vídeo" })).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Retirar o vídeo" }));
    const dialogo = screen.getByRole("dialog", { name: `Retirar o vídeo ${ID}?` });
    expect(within(dialogo).getByText(/as poses extraídas dele são apagadas/)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Retirar o vídeo" }));
    expect(await screen.findByText("O vídeo foi retirado.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retirar o vídeo" })).toBeNull();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.caminho)).toEqual([
      `${LAB}/videos/${V}/liberar`,
      `${LAB}/videos/${V}/retirar`,
    ]);
  });

  it("marca que o vídeo não serve, com o motivo, e desfaz", async () => {
    const usuario = userEvent.setup();
    const marcado = video({
      pode_treinar: false,
      motivos: ["nao-serve"],
      pode_extrair: false,
      nao_serve: "camera-lenta",
      nao_serve_em: "2026-12-28T12:00:00Z",
    });
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: [ok([video()]), ok([marcado]), ok([video()])],
        [`PUT ${LAB}/videos/${V}/nao-serve`]: ok(marcado),
        [`DELETE ${LAB}/videos/${V}/nao-serve`]: [problema(503, "banco-nao-configurado"), ok(video())],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Não serve" }));
    const dialogo = screen.getByRole("dialog", { name: `Marcar que o vídeo ${ID} não serve?` });
    const porque = within(dialogo).getByLabelText("Por quê");
    expect(
      within(porque)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(Object.values(pt.laboratorio.nao_serve));
    await usuario.selectOptions(porque, "tem câmera lenta");
    await usuario.click(within(dialogo).getByRole("button", { name: "Não serve" }));
    expect(await screen.findByText("Não serve: tem câmera lenta.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ motivo: "camera-lenta" });
    const desfazer = screen.getByRole("button", { name: 'Desfazer o "não serve"' });
    await usuario.click(desfazer);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(desfazer);
    expect(await screen.findByText("Pode treinar")).toBeInTheDocument();
    expect(screen.queryByText("Não serve: tem câmera lenta.")).toBeNull();
  });

  it("pagina pelo cursor da API", async () => {
    const pagina = Array.from({ length: 50 }, (_, i) =>
      video({ id: `v${String(i)}`, youtube_id: `ficticio${String(i + 100)}` }),
    );
    const { chamadas } = await montarSistema(
      { ...rotas, [`GET ${LAB}/videos`]: [ok(pagina), ok([video({ id: "ultimo", youtube_id: "ficticio999" })])] },
      { historico },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Mais antigos" }));
    expect(await screen.findByText("ficticio999")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mais antigos" })).toBeNull();
    const consultas = chamadas.filter((c) => c.caminho === `${LAB}/videos`).map((c) => new URLSearchParams(c.consulta));
    expect(consultas[0].get("limite")).toBe("50");
    expect([consultas[1].get("antes"), consultas[1].get("antes_id")]).toEqual(["2026-12-27T12:00:00Z", "v49"]);
  });
});
