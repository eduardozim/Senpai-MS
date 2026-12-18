import { Botao, Marca, SeletorIdioma, SeletorTema } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Copy } from "lucide-react";
import { useState, type SubmitEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams } from "react-router";

import { exigir } from "../api/cliente";
import { CHAVE_PERFIL } from "../api/consultas";
import { useSistema } from "../api/contexto";
import { Alerta, Campo } from "../componentes/campo";
import { QrCode } from "../componentes/qr-code";
import { mensagemErro } from "../erros";
import { destinoSeguro } from "../navegacao";

type Etapa =
  | { tipo: "credenciais" }
  | { tipo: "configurar"; uri: string; segredo: string }
  | { tipo: "codigos"; codigos: string[] }
  | { tipo: "verificar" };

/** O segredo em grupos de 4, para digitar no aplicativo sem se perder. */
export const agrupar = (segredo: string): string => segredo.replace(/(.{4})(?=.)/g, "$1 ");

/**
 * Tela de acesso (decisões Y6 e AA7): e-mail e senha; no primeiro acesso, a configuração do MFA com QR code e os
 * códigos de recuperação; nos outros, a verificação do código.
 */
export function Entrar() {
  const { t } = useTranslation();
  const { cliente, config } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const [parametros] = useSearchParams();
  const destino = destinoSeguro(parametros.get("volta"));

  const [etapa, setEtapa] = useState<Etapa>({ tipo: "credenciais" });
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [copiados, setCopiados] = useState(false);
  const [guardei, setGuardei] = useState(false);

  async function enviar(evento: SubmitEvent<HTMLFormElement>, acao: (dados: FormData) => Promise<void>) {
    evento.preventDefault();
    setErro(null);
    setEnviando(true);
    try {
      await acao(new FormData(evento.currentTarget));
    } catch (falha) {
      setErro(mensagemErro(t, falha));
    } finally {
      setEnviando(false);
    }
  }

  const bruto = (dados: FormData, campo: string) => {
    const valor = dados.get(campo);
    return typeof valor === "string" ? valor : "";
  };
  const texto = (dados: FormData, campo: string) => bruto(dados, campo).trim();

  function concluir() {
    consultas.removeQueries({ queryKey: CHAVE_PERFIL });
    void navegar(destino, { replace: true });
  }

  const entrar = (dados: FormData) =>
    exigir(
      cliente.POST("/api/v1/auth/login", {
        body: { email: texto(dados, "email"), senha: bruto(dados, "senha") },
      }),
    ).then(async ({ etapa: proxima }) => {
      if (proxima === "configurar_mfa") {
        const { uri, segredo } = await exigir(cliente.POST("/api/v1/auth/mfa/configurar"));
        setEtapa({ tipo: "configurar", uri, segredo });
      } else {
        setEtapa({ tipo: "verificar" });
      }
    });

  const ativar = (dados: FormData) =>
    exigir(cliente.POST("/api/v1/auth/mfa/ativar", { body: { codigo: texto(dados, "codigo") } })).then(
      ({ codigos }) => {
        setEtapa({ tipo: "codigos", codigos });
      },
    );

  const verificar = (dados: FormData) =>
    exigir(cliente.POST("/api/v1/auth/mfa/verificar", { body: { codigo: texto(dados, "codigo") } })).then(concluir);

  const recomecar = () => {
    setErro(null);
    setEtapa({ tipo: "credenciais" });
  };

  const campoCodigo = (
    <Campo
      rotulo={t("entrar.codigo")}
      name="codigo"
      required
      autoComplete="one-time-code"
      inputMode={etapa.tipo === "configurar" ? "numeric" : "text"}
      autoFocus
    />
  );

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <Marca />
        <div className="flex items-center gap-2">
          <SeletorIdioma />
          <SeletorTema />
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-6 px-4 py-8">
        {etapa.tipo === "credenciais" && (
          <form className="flex flex-col gap-4" onSubmit={(e) => void enviar(e, entrar)}>
            <h1 className="text-2xl font-bold">{t("entrar.titulo")}</h1>
            <Campo rotulo={t("entrar.email")} name="email" type="email" required autoComplete="username" autoFocus />
            <Campo rotulo={t("entrar.senha")} name="senha" type="password" required autoComplete="current-password" />
            <Alerta>{erro}</Alerta>
            <Botao type="submit" disabled={enviando}>
              {t("entrar.enviar")}
            </Botao>
          </form>
        )}

        {etapa.tipo === "configurar" && (
          <form className="flex flex-col gap-4" onSubmit={(e) => void enviar(e, ativar)}>
            <h1 className="text-2xl font-bold">{t("entrar.configurar.titulo")}</h1>
            <p className="text-texto-suave">{t("entrar.configurar.texto")}</p>
            <QrCode texto={etapa.uri} rotulo={t("entrar.configurar.qr")} />
            <div className="flex flex-col gap-1">
              <span className="text-sm font-medium">{t("entrar.configurar.segredo")}</span>
              <code className="rounded-md bg-superficie px-3 py-2 font-mono break-all">{agrupar(etapa.segredo)}</code>
            </div>
            {campoCodigo}
            <Alerta>{erro}</Alerta>
            <Botao type="submit" disabled={enviando}>
              {t("entrar.configurar.ativar")}
            </Botao>
          </form>
        )}

        {etapa.tipo === "codigos" && (
          <section className="flex flex-col gap-4" aria-labelledby="titulo-codigos">
            <h1 id="titulo-codigos" className="text-2xl font-bold">
              {t("entrar.codigos.titulo")}
            </h1>
            <p className="text-texto-suave">{t("entrar.codigos.texto")}</p>
            <ul className="grid grid-cols-2 gap-2 rounded-md bg-superficie p-4 font-mono">
              {etapa.codigos.map((codigo) => (
                <li key={codigo}>{codigo}</li>
              ))}
            </ul>
            <Botao
              type="button"
              variante="contorno"
              onClick={() =>
                void navigator.clipboard.writeText(etapa.codigos.join("\n")).then(() => {
                  setCopiados(true);
                })
              }
            >
              <Copy aria-hidden="true" className="size-4" />
              {t("entrar.codigos.copiar")}
            </Botao>
            {copiados && <p role="status">{t("entrar.codigos.copiados")}</p>}
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={guardei}
                onChange={(evento) => {
                  setGuardei(evento.target.checked);
                }}
              />
              {t("entrar.codigos.guardei")}
            </label>
            <Botao type="button" disabled={!guardei} onClick={concluir}>
              {t("entrar.codigos.continuar")}
            </Botao>
          </section>
        )}

        {etapa.tipo === "verificar" && (
          <form className="flex flex-col gap-4" onSubmit={(e) => void enviar(e, verificar)}>
            <h1 className="text-2xl font-bold">{t("entrar.verificar.titulo")}</h1>
            <p className="text-texto-suave">{t("entrar.verificar.texto")}</p>
            {campoCodigo}
            <Alerta>{erro}</Alerta>
            <Botao type="submit" disabled={enviando}>
              {t("entrar.verificar.enviar")}
            </Botao>
          </form>
        )}

        <div className="flex flex-wrap gap-4 text-sm">
          {(etapa.tipo === "configurar" || etapa.tipo === "verificar") && (
            <button type="button" className="text-secundaria underline underline-offset-4" onClick={recomecar}>
              {t("entrar.reiniciar")}
            </button>
          )}
          <a href={config.site} className="inline-flex items-center gap-1 text-secundaria underline underline-offset-4">
            <ArrowLeft aria-hidden="true" className="size-4" />
            {t("entrar.voltar_site")}
          </a>
        </div>
      </main>
    </div>
  );
}
