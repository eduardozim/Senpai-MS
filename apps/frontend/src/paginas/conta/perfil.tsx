import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ErroApi, exigir } from "../../api/cliente";
import { CHAVE_PERFIL, usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { useNomeGraduacao } from "../../graduacao";
import { CelularesConfiaveis } from "./celulares";
import { CHAVE_SESSOES } from "./consultas";
import { ReiniciarMfa } from "./mfa-reiniciar";

/**
 * Perfil: só o nome é editável. A graduação vem da lista fechada e é atribuída pelo gestor do dojo ou pelo
 * administrador (#173, ADR 0014); aqui ela aparece só para leitura, com e-mail, nascimento e MFA. Com o MFA ativo, o
 * reinício dele (MFA-2, #164). Os celulares confiáveis (#287) e as sessões ativas, com a atual marcada; as outras podem
 * ser encerradas aqui, uma a uma (CL5).
 */
export function PerfilConta() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const nomeGraduacao = useNomeGraduacao();
  const { data: perfil } = usePerfil();
  const { erro, enviando, enviar } = useEnvio();
  const [salvo, setSalvo] = useState(false);
  const [avisoSessao, setAvisoSessao] = useState<string | null>(null);
  const sessoes = useQuery({
    queryKey: CHAVE_SESSOES,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/auth/sessoes", { signal })),
  });

  if (perfil === undefined) {
    return null;
  }

  const salvar = async (dados: FormData) => {
    setSalvo(false);
    const novo = await exigir(cliente.PATCH("/api/v1/me", { body: { nome: campo(dados, "nome").trim() } }));
    consultas.setQueryData(CHAVE_PERFIL, novo);
    setSalvo(true);
  };

  const encerrar = async (sessaoId: string) => {
    setAvisoSessao(null);
    let texto = t("conta.sessoes.encerrada");
    try {
      await exigir(cliente.DELETE("/api/v1/auth/sessoes/{sessao_id}", { params: { path: { sessao_id: sessaoId } } }));
    } catch (falha) {
      if (!(falha instanceof ErroApi && falha.codigo === "sessao-nao-encontrada")) {
        throw falha;
      }
      texto = t("conta.sessoes.ja_encerrada");
    }
    setAvisoSessao(texto);
    void consultas.invalidateQueries({ queryKey: CHAVE_SESSOES });
  };

  return (
    <div className="flex flex-col gap-8">
      <form className="flex max-w-md flex-col gap-3" onSubmit={enviar(salvar)}>
        <h2 className="text-lg font-bold">{t("conta.perfil.titulo")}</h2>
        <Campo
          rotulo={t("cadastro.nome")}
          name="nome"
          required
          maxLength={120}
          defaultValue={perfil.nome}
          autoComplete="name"
        />
        <Alerta>{erro}</Alerta>
        {salvo && (
          <p role="status" className="text-sm">
            {t("conta.perfil.salvo")}
          </p>
        )}
        <div>
          <Botao type="submit" disabled={enviando}>
            {t("acoes.salvar")}
          </Botao>
        </div>
      </form>

      <section aria-labelledby="titulo-dados" className="flex flex-col gap-2">
        <h2 id="titulo-dados" className="text-lg font-bold">
          {t("conta.perfil.dados")}
        </h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-texto-suave">{t("conta.perfil.graduacao")}</dt>
          <dd>
            {nomeGraduacao(perfil.graduacao)}
            <span className="block text-texto-suave">{t("conta.perfil.dica_graduacao")}</span>
          </dd>
          <dt className="text-texto-suave">{t("entrar.email")}</dt>
          <dd>{perfil.email}</dd>
          <dt className="text-texto-suave">{t("cadastro.nascimento")}</dt>
          <dd>{datas.dia(`${perfil.data_nascimento}T12:00:00`)}</dd>
          <dt className="text-texto-suave">{t("conta.perfil.mfa")}</dt>
          <dd>{t(perfil.mfa_ativo ? "conta.perfil.mfa_ativo" : "conta.perfil.mfa_inativo")}</dd>
          <dt className="text-texto-suave">{t("conta.perfil.desde")}</dt>
          <dd>{datas.dia(perfil.criado_em)}</dd>
        </dl>
      </section>

      {perfil.mfa_ativo && <ReiniciarMfa />}

      <CelularesConfiaveis />

      <section aria-labelledby="titulo-sessoes" className="flex flex-col gap-2">
        <h2 id="titulo-sessoes" className="text-lg font-bold">
          {t("conta.sessoes.titulo")}
        </h2>
        <p className="max-w-prose text-sm text-texto-suave">{t("conta.sessoes.texto")}</p>
        {avisoSessao !== null && (
          <p role="status" className="text-sm">
            {avisoSessao}
          </p>
        )}
        {sessoes.isPending ? (
          <Carregando />
        ) : sessoes.isError ? (
          <FalhaAoCarregar erro={sessoes.error} tentar={() => void sessoes.refetch()} />
        ) : (
          <ul className="flex flex-col gap-2">
            {sessoes.data.map((sessao) => (
              <li key={sessao.id} className="rounded-md border border-borda p-3 text-sm">
                <p className="font-medium">
                  {t("conta.sessoes.item", { data: datas.instante(sessao.criada_em) })}
                  {sessao.atual && (
                    <span className="ml-2 rounded bg-fundo px-2 py-0.5 text-xs">{t("conta.sessoes.atual")}</span>
                  )}
                </p>
                <p className="text-texto-suave">
                  {t("conta.sessoes.uso", {
                    uso: datas.instante(sessao.ultimo_uso_em),
                    fim: datas.instante(sessao.expira_em),
                  })}
                </p>
                {!sessao.atual && (
                  <div className="mt-1">
                    <Confirmar
                      rotulo={t("conta.sessoes.encerrar")}
                      titulo={t("conta.sessoes.encerrar_titulo", { data: datas.instante(sessao.criada_em) })}
                      texto={t("conta.sessoes.encerrar_texto")}
                      acao={() => encerrar(sessao.id)}
                    />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
