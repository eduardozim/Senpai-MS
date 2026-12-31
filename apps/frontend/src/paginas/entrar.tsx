import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { exigir } from "../api/cliente";
import { CHAVE_PERFIL } from "../api/consultas";
import { useSistema } from "../api/contexto";
import { AvisoPrivacidade } from "../componentes/aviso-privacidade";
import { Alerta, Campo } from "../componentes/campo";
import { QrCode } from "../componentes/qr-code";
import { CLASSE_LINK, TelaPublica } from "../componentes/tela-publica";
import { campo, useEnvio } from "../formulario";
import { avisoDaEntrada, destinoSeguro } from "../navegacao";

type Etapa =
  | { tipo: "credenciais" }
  | { tipo: "configurar"; uri: string; segredo: string; validade: number }
  | { tipo: "codigos"; codigos: string[] }
  | { tipo: "verificar"; validade: number };

/** O segredo em grupos de 4, para digitar no aplicativo sem se perder. */
export const agrupar = (segredo: string): string => segredo.replace(/(.{4})(?=.)/g, "$1 ");

/**
 * Tela de acesso (decisões Y6 e AA7): e-mail e senha; no primeiro acesso, a configuração do MFA com QR code e os
 * códigos de recuperação; nos outros, a verificação do código, que não é pedida se ele ainda vale neste navegador
 * (#316). Com a validade em zero, a opção de não pedir o código não aparece.
 */
export function Entrar() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const [parametros] = useSearchParams();
  const destino = destinoSeguro(parametros.get("volta"));
  const aviso = avisoDaEntrada(useLocation().state);
  const { erro, setErro, enviando, enviar } = useEnvio();

  const [etapa, setEtapa] = useState<Etapa>({ tipo: "credenciais" });
  const [copiados, setCopiados] = useState(false);
  const [guardei, setGuardei] = useState(false);

  function concluir() {
    consultas.removeQueries({ queryKey: CHAVE_PERFIL });
    void navegar(destino, { replace: true });
  }

  const entrar = (dados: FormData) =>
    exigir(
      cliente.POST("/api/v1/auth/login", {
        body: { email: campo(dados, "email").trim(), senha: campo(dados, "senha") },
      }),
    ).then(async ({ etapa: proxima, validade_mfa_h: horas }) => {
      const validade = horas ?? 0;
      if (proxima === "concluido") {
        // O código ainda vale neste navegador (#316), ou MFA-1 em teste local: a sessão já está completa.
        concluir();
      } else if (proxima === "configurar_mfa") {
        const { uri, segredo } = await exigir(cliente.POST("/api/v1/auth/mfa/configurar"));
        setEtapa({ tipo: "configurar", uri, segredo, validade });
      } else {
        setEtapa({ tipo: "verificar", validade });
      }
    });

  const corpoDoCodigo = (dados: FormData) => ({
    codigo: campo(dados, "codigo").trim(),
    lembrar: dados.has("lembrar"),
  });

  const ativar = (dados: FormData) =>
    exigir(cliente.POST("/api/v1/auth/mfa/ativar", { body: corpoDoCodigo(dados) })).then(({ codigos }) => {
      setEtapa({ tipo: "codigos", codigos });
    });

  const verificar = (dados: FormData) =>
    exigir(cliente.POST("/api/v1/auth/mfa/verificar", { body: corpoDoCodigo(dados) })).then(concluir);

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

  const validade = etapa.tipo === "configurar" || etapa.tipo === "verificar" ? etapa.validade : 0;
  const opcaoLembrar = validade > 0 && (
    <div className="flex flex-col gap-1">
      <label className="flex items-center gap-2">
        <input type="checkbox" name="lembrar" defaultChecked aria-describedby="lembrar-ajuda" />
        {t("entrar.lembrar", { count: validade })}
      </label>
      <p id="lembrar-ajuda" className="text-sm text-texto-suave">
        {t("entrar.lembrar_ajuda")}
      </p>
    </div>
  );

  const rodape =
    etapa.tipo === "credenciais" ? (
      <>
        <Link to="/cadastro" className={CLASSE_LINK}>
          {t("entrar.criar_conta")}
        </Link>
        <Link to="/recuperar" className={CLASSE_LINK}>
          {t("entrar.esqueci")}
        </Link>
      </>
    ) : etapa.tipo === "codigos" ? null : (
      <button type="button" className={CLASSE_LINK} onClick={recomecar}>
        {t("entrar.reiniciar")}
      </button>
    );

  return (
    <TelaPublica rodape={rodape}>
      {etapa.tipo === "credenciais" && (
        <form className="flex flex-col gap-4" onSubmit={enviar(entrar)}>
          <h1 className="text-2xl font-bold">{t("entrar.titulo")}</h1>
          {aviso !== null && (
            <p role="status" className="rounded-md bg-superficie px-3 py-2 text-sm">
              {t("entrar.mfa_reiniciado")}
            </p>
          )}
          <Campo rotulo={t("entrar.email")} name="email" type="email" required autoComplete="username" autoFocus />
          <Campo rotulo={t("entrar.senha")} name="senha" type="password" required autoComplete="current-password" />
          <Alerta>{erro}</Alerta>
          <Botao type="submit" disabled={enviando}>
            {t("entrar.enviar")}
          </Botao>
          <AvisoPrivacidade curto />
        </form>
      )}

      {etapa.tipo === "configurar" && (
        <form className="flex flex-col gap-4" onSubmit={enviar(ativar)}>
          <h1 className="text-2xl font-bold">{t("entrar.configurar.titulo")}</h1>
          <p className="text-texto-suave">{t("entrar.configurar.texto")}</p>
          <QrCode texto={etapa.uri} rotulo={t("entrar.configurar.qr")} />
          <div className="flex flex-col gap-1">
            <span className="text-sm font-medium">{t("entrar.configurar.segredo")}</span>
            <code className="rounded-md bg-superficie px-3 py-2 font-mono break-all">{agrupar(etapa.segredo)}</code>
          </div>
          {campoCodigo}
          {opcaoLembrar}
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
        <form className="flex flex-col gap-4" onSubmit={enviar(verificar)}>
          <h1 className="text-2xl font-bold">{t("entrar.verificar.titulo")}</h1>
          <p className="text-texto-suave">{t("entrar.verificar.texto")}</p>
          {campoCodigo}
          {opcaoLembrar}
          <Alerta>{erro}</Alerta>
          <Botao type="submit" disabled={enviando}>
            {t("entrar.verificar.enviar")}
          </Botao>
        </form>
      )}
    </TelaPublica>
  );
}
