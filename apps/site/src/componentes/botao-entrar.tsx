import { Botao } from "@senpai/ui";
import { ArrowRight, LogIn } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { carregarEntrada } from "../config";

export type AcessoSistema = { tipo: "carregando" } | { tipo: "pronto"; endereco: string } | { tipo: "indisponivel" };

/** Lê uma vez o endereço da entrada do sistema de produção (decisão Z6), para o Entrar e o Começar agora. */
export function useAcessoSistema(carregar: () => Promise<string | null> = carregarEntrada): AcessoSistema {
  const [estado, setEstado] = useState<AcessoSistema>({ tipo: "carregando" });
  useEffect(() => {
    let ativo = true;
    void carregar().then((endereco) => {
      if (ativo) {
        setEstado(endereco === null ? { tipo: "indisponivel" } : { tipo: "pronto", endereco });
      }
    });
    return () => {
      ativo = false;
    };
  }, [carregar]);
  return estado;
}

/** Leva à tela de entrada do sistema de produção; sem configuração válida, fica desligado com aviso. */
export function BotaoEntrar({ estado }: { estado: AcessoSistema }) {
  const { t } = useTranslation();
  if (estado.tipo === "pronto") {
    return (
      <Botao asChild>
        <a href={estado.endereco}>
          <LogIn aria-hidden="true" className="size-4" />
          {t("entrar.rotulo")}
        </a>
      </Botao>
    );
  }
  return (
    <div className="flex items-center gap-2">
      {estado.tipo === "indisponivel" && (
        <p role="status" className="max-w-56 text-xs text-texto-suave">
          {t("entrar.indisponivel")}
        </p>
      )}
      <Botao
        type="button"
        disabled
        aria-busy={estado.tipo === "carregando"}
        title={estado.tipo === "carregando" ? t("entrar.carregando") : t("entrar.indisponivel")}
      >
        <LogIn aria-hidden="true" className="size-4" />
        {t("entrar.rotulo")}
      </Botao>
    </div>
  );
}

/** "Começar agora" (handoff v2.1): leva ao cadastro do mesmo sistema; sem configuração, não aparece. */
export function BotaoComecar({ estado }: { estado: AcessoSistema }) {
  const { t } = useTranslation();
  if (estado.tipo !== "pronto") {
    return null;
  }
  return (
    <Botao asChild tamanho="grande" className="self-start rounded-full">
      <a href={new URL("cadastro", estado.endereco).href}>
        {t("inicio.hero.comecar")}
        <ArrowRight aria-hidden="true" className="size-4" />
      </a>
    </Botao>
  );
}
