import { Botao } from "@senpai/ui";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";

const TAMANHO = 50;
const CHAVE = ["admin", "dojos"] as const;

/** "Criar dojo" (decisão GG4): nome e e-mail do primeiro gestor, com confirmação; o convite vai por e-mail. */
function CriarDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const [nome, setNome] = useState("");
  const [email, setEmail] = useState("");
  const [criado, setCriado] = useState<{ id: string; nome: string; email: string } | null>(null);
  const nomeLimpo = nome.trim();
  const emailLimpo = email.trim();

  return (
    <section aria-labelledby={id} className="flex max-w-md flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("admin.criar.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{t("admin.criar.texto")}</p>
      <Campo
        rotulo={t("admin.criar.nome")}
        name="nome"
        required
        maxLength={120}
        value={nome}
        onChange={(evento) => {
          setNome(evento.target.value);
        }}
      />
      <Campo
        rotulo={t("admin.criar.email")}
        name="email"
        type="email"
        required
        maxLength={320}
        value={email}
        onChange={(evento) => {
          setEmail(evento.target.value);
        }}
      />
      {criado !== null && (
        <p role="status" className="flex flex-wrap gap-x-1 text-sm">
          <span>{t("admin.criar.criado", { nome: criado.nome, email: criado.email })}</span>
          <Link to={`/dojo/${criado.id}`} className="underline">
            {t("admin.criar.abrir")}
          </Link>
        </p>
      )}
      <div>
        <Confirmar
          rotulo={t("admin.criar.botao")}
          titulo={t("admin.criar.confirmar_titulo", { nome: nomeLimpo, email: emailLimpo })}
          texto={t("admin.criar.confirmar_texto")}
          variante="primaria"
          desabilitado={nomeLimpo === "" || emailLimpo === ""}
          acao={async () => {
            setCriado(null);
            const dojo = await exigir(
              cliente.POST("/api/v1/dojos", { body: { nome: nomeLimpo, gestor_email: emailLimpo } }),
            );
            setCriado({ id: dojo.id, nome: dojo.nome, email: emailLimpo });
            setNome("");
            setEmail("");
            await consultas.invalidateQueries({ queryKey: CHAVE });
          }}
        />
      </div>
    </section>
  );
}

/** Lista de dojos da plataforma (decisão GG3): só metadados e contagens, páginas de 50 pelo cursor da API. */
function ListaDojos() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const datas = useDatas();
  const id = useId();
  const dojos = useInfiniteQuery({
    queryKey: CHAVE,
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/dojos", {
          params: { query: { limite: TAMANHO, ...(pageParam ?? {}) } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => {
      const ultimo = pagina.at(-1);
      return pagina.length < TAMANHO || ultimo === undefined ? null : { antes: ultimo.criado_em, antes_id: ultimo.id };
    },
  });

  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("admin.dojos.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{t("admin.dojos.texto")}</p>
      {dojos.isPending ? (
        <Carregando />
      ) : dojos.isError ? (
        <FalhaAoCarregar erro={dojos.error} tentar={() => void dojos.refetch()} />
      ) : dojos.data.pages.flat().length === 0 ? (
        <p className="text-sm text-texto-suave">{t("admin.dojos.vazio")}</p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-borda">
                  <th scope="col" className="p-2">
                    {t("admin.dojos.nome")}
                  </th>
                  <th scope="col" className="p-2">
                    {t("admin.dojos.criado_em")}
                  </th>
                  <th scope="col" className="p-2 text-right">
                    {t("admin.dojos.gestores")}
                  </th>
                  <th scope="col" className="p-2 text-right">
                    {t("admin.dojos.professores")}
                  </th>
                  <th scope="col" className="p-2 text-right">
                    {t("admin.dojos.kendocas")}
                  </th>
                  <th scope="col" className="p-2 text-right">
                    {t("admin.dojos.convites")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {dojos.data.pages.flat().map((dojo) => (
                  <tr key={dojo.id} className="border-b border-borda">
                    <th scope="row" className="p-2 font-medium">
                      <Link to={`/dojo/${dojo.id}`} className="underline">
                        {dojo.nome}
                      </Link>
                    </th>
                    <td className="p-2 text-texto-suave">{datas.dia(dojo.criado_em)}</td>
                    <td className="p-2 text-right tabular-nums">{dojo.gestores}</td>
                    <td className="p-2 text-right tabular-nums">{dojo.professores}</td>
                    <td className="p-2 text-right tabular-nums">{dojo.kendocas}</td>
                    <td className="p-2 text-right tabular-nums">{dojo.convites_pendentes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {dojos.hasNextPage && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                disabled={dojos.isFetchingNextPage}
                onClick={() => void dojos.fetchNextPage()}
              >
                {t("admin.dojos.mais")}
              </Botao>
            </div>
          )}
        </>
      )}
    </section>
  );
}

/**
 * Administração da plataforma (F07-07d, #154; decisões FF8 e GG2 a GG4): só para o administrador. Quem não é vê
 * "sem acesso" sem chamar a API; a autorização continua no backend. Conta sem vínculo com dojo fica fora da tela.
 */
export function AdminDojos() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  if (!perfil.administrador) {
    return (
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("admin.sem_acesso.titulo")}</h1>
        <p className="text-texto-suave">{t("admin.sem_acesso.texto")}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl font-bold">{t("admin.titulo")}</h1>
      <CriarDojo />
      <ListaDojos />
    </div>
  );
}
