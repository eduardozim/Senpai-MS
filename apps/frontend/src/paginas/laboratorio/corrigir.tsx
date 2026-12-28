import { useQueryClient } from "@tanstack/react-query";
import { Botao } from "@senpai/ui";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, type Fonte } from "../../laboratorio";

/** Corrige o nome e o endereço da fonte (CA1) e apaga a que nunca teve vídeo (CA2 e CA3; o servidor confere). */
export function CorrigirOuApagar({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  const id = useId();
  const [corrigindo, setCorrigindo] = useState(false);
  const [corrigida, setCorrigida] = useState(false);
  const { erro, setErro, enviando, enviar } = useEnvio();
  const caminho = { params: { path: { fonte_id: fonte.id } } };

  const salvar = async (dados: FormData) => {
    // Gravação própria não tem o campo do endereço: o que houver fica como está.
    const endereco = fonte.tipo === "youtube" ? campo(dados, "endereco").trim() || null : fonte.endereco;
    await exigir(
      cliente.PUT("/api/v1/admin/laboratorio/fontes/{fonte_id}", {
        ...caminho,
        body: { nome: campo(dados, "nome").trim(), endereco },
      }),
    );
    await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
    setCorrigindo(false);
    setCorrigida(true);
  };

  if (corrigindo) {
    return (
      <form aria-labelledby={id} className="mt-3 flex w-full max-w-md flex-col gap-3" onSubmit={enviar(salvar)}>
        <h2 id={id} className="text-lg font-bold">
          {t("laboratorio.corrigir.titulo")}
        </h2>
        <Campo
          rotulo={t("laboratorio.criar.nome")}
          name="nome"
          required
          maxLength={200}
          defaultValue={fonte.nome}
          autoFocus
        />
        {fonte.tipo === "youtube" && (
          <Campo
            rotulo={t("laboratorio.criar.endereco")}
            name="endereco"
            type="url"
            maxLength={300}
            defaultValue={fonte.endereco ?? ""}
          />
        )}
        <p className="text-sm text-texto-suave">{t("laboratorio.corrigir.tipo")}</p>
        <Alerta>{erro}</Alerta>
        <div className="flex flex-wrap gap-2">
          <Botao type="submit" disabled={enviando}>
            {t("laboratorio.corrigir.salvar")}
          </Botao>
          <Botao
            type="button"
            variante="contorno"
            disabled={enviando}
            onClick={() => {
              setErro(null);
              setCorrigindo(false);
            }}
          >
            {t("laboratorio.corrigir.cancelar")}
          </Botao>
        </div>
      </form>
    );
  }
  return (
    <div className="mt-3 flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          onClick={() => {
            setCorrigida(false);
            setCorrigindo(true);
          }}
        >
          {t("laboratorio.corrigir.abrir")}
        </Botao>
        <Confirmar
          rotulo={t("laboratorio.apagar.botao")}
          titulo={t("laboratorio.apagar.titulo", { nome: fonte.nome })}
          texto={t("laboratorio.apagar.texto")}
          acao={async () => {
            await exigir(cliente.DELETE("/api/v1/admin/laboratorio/fontes/{fonte_id}", caminho));
            // Sai antes de reler: a página de uma fonte apagada diria que ela não existe.
            await navegar("/admin/laboratorio", { replace: true });
            await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
          }}
        />
      </div>
      {corrigida && (
        <p role="status" className="text-sm">
          {t("laboratorio.corrigir.corrigida")}
        </p>
      )}
    </div>
  );
}
