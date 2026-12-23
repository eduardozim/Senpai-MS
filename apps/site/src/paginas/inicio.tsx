import { ClipboardCheck, ScanEye, ShieldCheck, Users } from "lucide-react";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { BotaoComecar, BotaoEntrar, useAcessoSistema } from "../componentes/botao-entrar";
import { Cabecalho } from "../componentes/cabecalho";
import { CartaoTelemetria } from "../componentes/cartao-telemetria";
import { IlustracaoDojo } from "../componentes/ilustracao-dojo";
import { Rodape } from "../componentes/rodape";

const RECURSOS = [
  { chave: "navegador", Icone: ScanEye },
  { chave: "medicao", Icone: ClipboardCheck },
  { chave: "dojo", Icone: Users },
] as const;

const PASSOS = ["passo1", "passo2", "passo3", "passo4"] as const;
const PRIVACIDADE = ["menores", "treino", "escolhas"] as const;

/** A homepage institucional (decisão Z5; handoff v2.1). Não há link para a subpágina de ambientes. */
export function Inicio({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t, i18n } = useTranslation();
  const acesso = useAcessoSistema(carregarEntrada);

  useEffect(() => {
    document.title = t("titulo");
  }, [t, i18n.language]);

  return (
    <div className="flex min-h-screen flex-col">
      <Cabecalho>
        <BotaoEntrar estado={acesso} />
      </Cabecalho>
      <main className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col gap-20 px-4 py-12 leading-[1.6]">
        <section aria-labelledby="hero" className="grid items-center gap-12 md:grid-cols-2">
          <div className="flex flex-col gap-5">
            <p className="border-l-2 border-aka pl-3 text-xs font-semibold tracking-widest text-aka uppercase">
              {t("inicio.hero.etiqueta")}
            </p>
            <h1 id="hero" className="text-[clamp(2.25rem,4vw,3.25rem)] leading-[1.1] font-bold tracking-tight">
              {t("inicio.hero.titulo")}
            </h1>
            <p className="text-lg text-texto-suave">{t("inicio.hero.texto")}</p>
            <BotaoComecar estado={acesso} />
            <p className="font-titulo text-xl font-semibold text-secundaria">{t("inicio.hero.assinatura")}</p>
          </div>
          <div className="relative mx-auto w-full max-w-sm pb-28">
            <div className="mx-auto w-60 overflow-hidden rounded-[2.5rem] border-8 border-video shadow-2xl ring-1 ring-borda [transform:perspective(1000px)_rotateY(-8deg)]">
              <IlustracaoDojo className="block aspect-[9/16] w-full" />
            </div>
            <CartaoTelemetria className="absolute right-0 bottom-0" />
          </div>
        </section>

        <section aria-labelledby="faz" className="flex flex-col gap-6">
          <h2 id="faz" className="text-[1.75rem] font-semibold">
            {t("inicio.faz.titulo")}
          </h2>
          <ul className="grid gap-4 md:grid-cols-3">
            {RECURSOS.map(({ chave, Icone }) => (
              <li key={chave} className="flex flex-col gap-2 rounded-lg border border-borda bg-superficie p-5">
                <Icone aria-hidden="true" className="size-6 text-primaria" />
                <h3 className="text-lg">{t(`inicio.faz.${chave}.titulo`)}</h3>
                <p className="text-texto-suave">{t(`inicio.faz.${chave}.texto`)}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="como" className="flex flex-col gap-6">
          <h2 id="como" className="text-[1.75rem] font-semibold">
            {t("inicio.como.titulo")}
          </h2>
          <ol className="grid gap-4 md:grid-cols-4">
            {PASSOS.map((passo, indice) => (
              <li key={passo} className="flex flex-col gap-2">
                <span aria-hidden="true" className="text-3xl font-bold text-secundaria">
                  {indice + 1}
                </span>
                <h3 className="text-lg">{t(`inicio.como.${passo}.titulo`)}</h3>
                <p className="text-texto-suave">{t(`inicio.como.${passo}.texto`)}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="privacidade" className="flex flex-col gap-4 rounded-lg bg-superficie p-6">
          <h2 id="privacidade" className="flex items-center gap-2 text-[1.75rem] font-semibold">
            <ShieldCheck aria-hidden="true" className="size-6 text-secundaria" />
            {t("inicio.privacidade.titulo")}
          </h2>
          <ul className="flex list-disc flex-col gap-2 pl-5 text-texto-suave">
            {PRIVACIDADE.map((item) => (
              <li key={item}>{t(`inicio.privacidade.${item}`)}</li>
            ))}
          </ul>
        </section>
      </main>
      <Rodape />
    </div>
  );
}
