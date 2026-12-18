import { Botao } from "@senpai/ui";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

export function NaoEncontrado() {
  const { t } = useTranslation();
  return (
    <main className="mx-auto flex max-w-md flex-col items-start gap-4 px-4 py-16">
      <h1 className="text-2xl font-bold">{t("nao_encontrado.titulo")}</h1>
      <p className="text-texto-suave">{t("nao_encontrado.texto")}</p>
      <Botao asChild variante="contorno">
        <Link to="/">{t("nao_encontrado.voltar")}</Link>
      </Botao>
    </main>
  );
}
