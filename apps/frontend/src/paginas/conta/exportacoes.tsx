import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "../../api/esquema";
import { Alerta } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useEnvio } from "../../formulario";

type Exportacao = components["schemas"]["ExportacaoSaida"];
type Url = components["schemas"]["UrlSaida"];

interface Props {
  chave: readonly unknown[];
  listar: (signal: AbortSignal) => Promise<Exportacao[]>;
  pedir: (incluirMidia: boolean) => Promise<unknown>;
  gerarUrl: (id: string) => Promise<Url>;
}

/**
 * Exportação dos dados (decisão BB7): pedir, com a mídia desligada por padrão; acompanhar; baixar por uma URL de 5
 * minutos, gerada só no clique e mostrada como link (a URL não vai para logs).
 */
export function Exportacoes({ chave, listar, pedir, gerarUrl }: Props) {
  const { t } = useTranslation();
  const datas = useDatas();
  const consultas = useQueryClient();
  const idMidia = useId();
  const [midia, setMidia] = useState(false);
  const [urls, setUrls] = useState<Partial<Record<string, Url>>>({});
  const pedido = useEnvio();
  const download = useEnvio();
  const lista = useQuery({ queryKey: chave, queryFn: ({ signal }) => listar(signal) });

  return (
    <section aria-labelledby={`${idMidia}-titulo`} className="flex flex-col gap-3">
      <h2 id={`${idMidia}-titulo`} className="text-lg font-bold">
        {t("conta.exportacao.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{t("conta.exportacao.texto")}</p>
      <div className="flex items-center gap-2">
        <input
          id={idMidia}
          type="checkbox"
          checked={midia}
          onChange={(evento) => {
            setMidia(evento.target.checked);
          }}
        />
        <label htmlFor={idMidia} className="text-sm">
          {t("conta.exportacao.midia")}
        </label>
      </div>
      <Alerta>{pedido.erro}</Alerta>
      <div className="flex gap-2">
        <Botao
          type="button"
          disabled={pedido.enviando}
          onClick={() =>
            void pedido.executar(async () => {
              await pedir(midia);
              await consultas.invalidateQueries({ queryKey: chave });
            })
          }
        >
          {t("conta.exportacao.pedir")}
        </Botao>
        <Botao type="button" variante="contorno" onClick={() => void lista.refetch()}>
          {t("acoes.atualizar")}
        </Botao>
      </div>
      <Alerta>{download.erro}</Alerta>
      {lista.isPending ? (
        <Carregando />
      ) : lista.isError ? (
        <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />
      ) : lista.data.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("conta.exportacao.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {lista.data.map((item) => {
            const url = urls[item.id];
            return (
              <li key={item.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
                <p>
                  {t("conta.exportacao.item", {
                    data: datas.instante(item.criada_em),
                    situacao: t(`conta.exportacao.situacoes.${item.situacao}`),
                  })}
                </p>
                {item.disponivel && item.expira_em !== null && (
                  <p className="text-texto-suave">
                    {t("conta.exportacao.expira", { data: datas.instante(item.expira_em) })}
                  </p>
                )}
                {item.disponivel &&
                  (url === undefined ? (
                    <div>
                      <Botao
                        type="button"
                        tamanho="pequeno"
                        variante="contorno"
                        disabled={download.enviando}
                        onClick={() =>
                          void download.executar(async () => {
                            const nova = await gerarUrl(item.id);
                            setUrls((atuais) => ({ ...atuais, [item.id]: nova }));
                          })
                        }
                      >
                        {t("conta.exportacao.gerar_link")}
                      </Botao>
                    </div>
                  ) : (
                    <a href={url.url} download className="font-medium text-secundaria underline">
                      {t("conta.exportacao.baixar", { data: datas.instante(url.expira_em) })}
                    </a>
                  ))}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
