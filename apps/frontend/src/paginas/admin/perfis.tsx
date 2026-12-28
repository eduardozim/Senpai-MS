import { Check, Minus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { usePerfil } from "../../api/consultas";
import { Celula, Linha, Tabela } from "../../componentes/tabela";
import PERFIS from "../../perfis-de-usuario.json";

type Grupo = keyof typeof PERFIS;
const GRUPOS = Object.keys(PERFIS) as Grupo[];
const COLUNAS = ["kendoca", "professor", "gestor", "responsavel", "administrador"] as const;

/** A resposta sempre em texto; o ícone só reforça (PU4). */
function Resposta({ valor }: { valor: string }) {
  const { t } = useTranslation();
  const negada = valor === "nao";
  const Icone = negada ? Minus : Check;
  return (
    <span className={negada ? "text-texto-suave" : "font-medium"}>
      <Icone aria-hidden="true" className="mr-1 inline size-4 align-text-bottom" />
      {t(`perfis.respostas.${valor}`)}
    </span>
  );
}

/**
 * Perfis de usuários (#281, etapa 4a; PU1 a PU6), só para o administrador e só leitura. A tabela é um resumo da matriz
 * de autorização, e um teste do backend confere uma com a outra. Quem autoriza é o servidor.
 */
export function AdminPerfis() {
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
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold">{t("perfis.titulo")}</h1>
        <p className="text-sm text-texto-suave">{t("perfis.texto")}</p>
      </div>
      {GRUPOS.map((grupo) => {
        const nome = t(`perfis.grupos.${grupo}`);
        return (
          <section key={grupo} className="flex flex-col gap-2">
            <h2 className="text-lg font-bold">{nome}</h2>
            <Tabela
              rotulo={t("perfis.tabela", { grupo: nome })}
              colunas={[t("perfis.acao"), ...COLUNAS.map((coluna) => t(`perfis.perfis.${coluna}`))]}
              fixa
            >
              {PERFIS[grupo].map((linha) => (
                <Linha key={linha.id}>
                  <Celula principal>{t(`perfis.acoes.${linha.id}`)}</Celula>
                  {COLUNAS.map((coluna) => (
                    <Celula key={coluna} rotulo={t(`perfis.perfis.${coluna}`)}>
                      <Resposta valor={linha.respostas[coluna]} />
                    </Celula>
                  ))}
                </Linha>
              ))}
            </Tabela>
          </section>
        );
      })}
      <section className="flex flex-col gap-2 text-sm">
        <h2 className="text-lg font-bold">{t("perfis.notas.titulo")}</h2>
        <ul className="list-disc pl-5">
          <li>{t("perfis.notas.dojo")}</li>
          <li>{t("perfis.notas.responsavel")}</li>
          <li>{t("perfis.notas.administrador")}</li>
        </ul>
      </section>
      <section className="flex flex-col gap-2 text-sm">
        <h2 className="text-lg font-bold">{t("perfis.trocar.titulo")}</h2>
        <ul className="list-disc pl-5">
          <li>
            {t("perfis.trocar.membros")}{" "}
            <Link to="/admin/dojos" className="underline">
              {t("perfis.trocar.abrir")}
            </Link>
          </li>
          <li>{t("perfis.trocar.administrador")}</li>
        </ul>
      </section>
    </div>
  );
}
