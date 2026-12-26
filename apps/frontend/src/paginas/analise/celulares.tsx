import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { ErroApi, exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";

type CameraDaConta = components["schemas"]["CameraSaida"];

/** `ausente`: marcado, mas fora da lista (o app fechou ou parou de anunciar). */
export type SituacaoCelular = "pronta" | "pausada" | "em_uso" | "ausente";

export interface Celular {
  id: string;
  nome: string;
  situacao: SituacaoCelular;
}

const INTERVALO_MS = 3_000;

/** O servidor está sem o gateway ou não aceita o app: não há o que listar até a página recarregar. */
const desligado = (erro: unknown) => erro instanceof ErroApi && erro.status === 503;

const situacaoDe = (camera: CameraDaConta): SituacaoCelular => (camera.em_uso ? "em_uso" : camera.estado);

/**
 * Os celulares anunciados na conta (F08-08g, #258), a cada 3 s enquanto `ativo` e com a página visível (GG4). Os
 * marcados que saíram da lista continuam nela como `ausente` (GG1). `null`: a lista não aparece (GG2).
 */
export function useCelulares(ativo: boolean, marcados: readonly { id: string; nome: string }[]): Celular[] | null {
  const { cliente } = useSistema();
  const consulta = useQuery({
    queryKey: ["celulares"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/me/cameras", { signal })),
    enabled: ativo,
    retry: false,
    gcTime: 0,
    refetchInterval: ({ state }) => (desligado(state.error) ? false : INTERVALO_MS),
    refetchIntervalInBackground: false,
  });
  const fora = desligado(consulta.error);
  if ((consulta.data === undefined || fora) && marcados.length === 0) {
    return null;
  }
  const anunciados = fora ? [] : (consulta.data ?? []);
  const presentes = new Set(anunciados.map((camera) => camera.id));
  return [
    ...anunciados.map((camera) => ({ id: camera.id, nome: camera.nome, situacao: situacaoDe(camera) })),
    ...marcados.filter(({ id }) => !presentes.has(id)).map((m) => ({ ...m, situacao: "ausente" as const })),
  ];
}

export function SeusCelulares({
  celulares,
  marcados,
  cheio,
  aoAlternar,
}: {
  celulares: Celular[];
  marcados: ReadonlySet<string>;
  /** A luta já tem o máximo de câmeras. */
  cheio: boolean;
  aoAlternar: (celular: Celular, ligar: boolean) => void;
}) {
  const { t } = useTranslation();
  return (
    <div role="group" aria-labelledby="seus-celulares" className="flex flex-col gap-2">
      <h3 id="seus-celulares" className="font-medium">
        {t("ao_vivo.celulares.titulo")}
      </h3>
      {celulares.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("ao_vivo.celulares.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {celulares.map((celular) => {
            const marcado = marcados.has(celular.id);
            return (
              <li key={celular.id} className="flex flex-wrap items-center gap-2 text-sm">
                <input
                  id={`celular-${celular.id}`}
                  type="checkbox"
                  checked={marcado}
                  disabled={!marcado && (cheio || celular.situacao !== "pronta")}
                  onChange={(evento) => {
                    aoAlternar(celular, evento.target.checked);
                  }}
                />
                <label htmlFor={`celular-${celular.id}`}>{celular.nome}</label>
                {celular.situacao !== "pronta" && (
                  <span className="text-texto-suave">{t(`ao_vivo.celulares.${celular.situacao}`)}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
