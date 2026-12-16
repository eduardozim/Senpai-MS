import { Botao } from "@senpai/ui";
import { LogIn } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { carregarEntrada } from "../config";

type Estado = { tipo: "carregando" } | { tipo: "pronto"; endereco: string } | { tipo: "indisponivel" };

/** Leva à tela de entrada do sistema de produção (decisão Z6); sem configuração válida, fica desligado com aviso. */
export function BotaoEntrar({ carregar = carregarEntrada }: { carregar?: () => Promise<string | null> }) {
  const { t } = useTranslation();
  const [estado, setEstado] = useState<Estado>({ tipo: "carregando" });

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
