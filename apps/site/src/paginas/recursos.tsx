import { Estado } from "@senpai/ui";
import { Camera, Check, GraduationCap, Radio, Swords, Target } from "lucide-react";
import { useTranslation } from "react-i18next";

import { CenaEditorial, type ImagemEditorial } from "../componentes/cena-editorial";
import { ChamadaFinal } from "../componentes/chamada-final";
import { Abertura, Pagina, SeloExemplo } from "../componentes/pagina";

const MODULOS: readonly {
  chave: "lutas" | "keiko" | "ensino";
  imagem: ImagemEditorial;
  overlay: boolean;
  Icone: typeof Swords;
  pontos: readonly string[];
}[] = [
  {
    chave: "lutas",
    imagem: "shiai",
    overlay: true,
    Icone: Swords,
    pontos: ["p1", "p2", "p3"],
  },
  {
    chave: "keiko",
    imagem: "keiko",
    overlay: false,
    Icone: Target,
    pontos: ["p1", "p2", "p3"],
  },
  {
    chave: "ensino",
    imagem: "sensei",
    overlay: false,
    Icone: GraduationCap,
    pontos: ["p1", "p2", "p3"],
  },
];

const CAMERAS = ["cam1", "cam2", "cam3", "cam4"] as const;

/**
 * Página Recursos (/recursos/): apresenta em detalhes comerciais os quatro modos operacionais reais do SenpAI —
 * Lutas (Shiai), Luta ao Vivo e Multi-câmera, Treinos (Keiko) e Gestão de Ensino no Dojo.
 */
export function Recursos({ carregarEntrada }: { carregarEntrada?: () => Promise<string | null> }) {
  const { t } = useTranslation();

  return (
    <Pagina atual="recursos" titulo="recursos.titulo_aba" carregarEntrada={carregarEntrada}>
      {(acesso) => (
        <>
          <Abertura prefixo="recursos" />

          <div className="flex flex-col gap-16">
            {MODULOS.map(({ chave, imagem, overlay, Icone, pontos }, indice) => (
              <section
                key={chave}
                aria-labelledby={`modulo-${chave}`}
                className="grid items-center gap-8 rounded-lg border border-borda bg-superficie p-6 shadow-xs md:grid-cols-2 md:p-8"
              >
                <div className={indice % 2 === 1 ? "md:order-2" : undefined}>
                  <CenaEditorial imagem={imagem} rotulo={`recursos.${chave}.imagem`} overlay={overlay} />
                </div>
                <div className="flex flex-col gap-4">
                  <div className="flex items-center gap-2 text-xs font-semibold tracking-widest text-secundaria uppercase">
                    <Icone aria-hidden="true" className="size-4" />
                    <span>{t(`recursos.${chave}.etiqueta`)}</span>
                  </div>
                  <h2 id={`modulo-${chave}`} className="text-[1.75rem] leading-tight font-semibold">
                    {t(`recursos.${chave}.titulo`)}
                  </h2>
                  <p className="text-texto-suave">{t(`recursos.${chave}.texto`)}</p>
                  <ul className="flex flex-col gap-2 pt-1 text-sm">
                    {pontos.map((ponto) => (
                      <li key={ponto} className="flex items-start gap-2.5">
                        <Check aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-sucesso" />
                        <span>{t(`recursos.${chave}.pontos.${ponto}`)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </section>
            ))}

            {/* Seção escura dedicada à captura ao vivo e fusão multi-câmera (até 4 câmeras) */}
            <section
              aria-labelledby="modulo-multicamera"
              className="dark flex flex-col gap-6 rounded-lg border border-borda bg-fundo p-6 text-texto shadow-xl md:p-10"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-col gap-1">
                  <p className="flex items-center gap-2 text-xs font-semibold tracking-widest text-secundaria uppercase">
                    <Radio aria-hidden="true" className="size-4" />
                    <span>{t("recursos.multicamera.etiqueta")}</span>
                  </p>
                  <h2 id="modulo-multicamera" className="text-[1.75rem] leading-tight font-semibold">
                    {t("recursos.multicamera.titulo")}
                  </h2>
                </div>
                <SeloExemplo />
              </div>

              <p className="max-w-3xl text-texto-suave">{t("recursos.multicamera.texto")}</p>

              <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {CAMERAS.map((cam) => (
                  <li
                    key={cam}
                    className="flex flex-col justify-between gap-3 rounded-md border border-borda bg-superficie p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-sm font-semibold">
                        <Camera aria-hidden="true" className="size-4 text-secundaria" />
                        {t(`recursos.multicamera.grade.${cam}.nome`)}
                      </span>
                      <Estado tipo="sucesso" className="text-xs">
                        {t("recursos.multicamera.conectada")}
                      </Estado>
                    </div>
                    <p className="text-xs text-texto-suave">{t(`recursos.multicamera.grade.${cam}.fonte`)}</p>
                  </li>
                ))}
              </ul>

              <p className="border-l-2 border-secundaria pl-3 text-sm text-texto-suave">
                {t("recursos.multicamera.fusao")}
              </p>
            </section>
          </div>

          <ChamadaFinal acesso={acesso} linkSecundario={{ href: "/tecnologia/", chave: "cta.tecnologia" }} />
        </>
      )}
    </Pagina>
  );
}
