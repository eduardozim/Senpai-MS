import { useTranslation } from "react-i18next";
import { Outlet } from "react-router";

/** Moldura da conta: só o título; as telas estão no menu (#281). */
export function LayoutConta() {
  const { t } = useTranslation();
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("conta.titulo")}</h1>
      <Outlet />
    </div>
  );
}
