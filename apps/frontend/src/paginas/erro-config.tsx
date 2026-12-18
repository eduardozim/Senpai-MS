import { Marca } from "@senpai/ui";
import { useTranslation } from "react-i18next";

/** Sem `config.json` válido o sistema não abre (decisão AA4). */
export function ErroConfig() {
  const { t } = useTranslation();
  return (
    <main role="alert" className="mx-auto flex max-w-md flex-col items-start gap-4 px-4 py-16">
      <Marca />
      <h1 className="text-2xl font-bold">{t("config.titulo")}</h1>
      <p className="text-texto-suave">{t("config.texto")}</p>
    </main>
  );
}
