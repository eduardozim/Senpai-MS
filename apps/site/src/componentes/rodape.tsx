import { MARCA } from "@senpai/ui";
import { useTranslation } from "react-i18next";

export function Rodape() {
  const { t } = useTranslation();
  return (
    <footer className="border-t border-borda">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-1 px-4 py-6 text-sm text-texto-suave">
        <p>{t("rodape.aviso")}</p>
        <p>{`© ${String(new Date().getFullYear())} ${MARCA}`}</p>
      </div>
    </footer>
  );
}
