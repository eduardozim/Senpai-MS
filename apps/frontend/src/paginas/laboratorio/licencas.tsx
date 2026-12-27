import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, hojeEmSaoPaulo, type Fonte, type Licenca } from "../../laboratorio";
import { useLicencas } from "./consultas";

/** O que a licença declara; sem um deles, os vídeos ficam bloqueados. */
const TERMOS = ["permite_treino", "permite_comercial", "sem_menores", "filmados_autorizaram"] as const;
type Termos = Pick<Licenca, (typeof TERMOS)[number]>;
/** Todos começam desmarcados (LD5): cada declaração é um ato de quem registra. */
const NENHUM: Termos = {
  permite_treino: false,
  permite_comercial: false,
  sem_menores: false,
  filmados_autorizaram: false,
};

function RegistrarLicenca({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const [termos, setTermos] = useState<Termos>(NENHUM);
  const [inicio, setInicio] = useState(() => hojeEmSaoPaulo());
  const [registrada, setRegistrada] = useState(false);
  const { erro, enviando, enviar } = useEnvio();

  const registrar = async (dados: FormData, formulario: HTMLFormElement) => {
    setRegistrada(false);
    await exigir(
      cliente.POST("/api/v1/admin/laboratorio/fontes/{fonte_id}/licencas", {
        params: { path: { fonte_id: fonte.id } },
        body: {
          ...termos,
          vale_de: inicio,
          vale_ate: campo(dados, "vale_ate") || null,
          referencia: campo(dados, "referencia").trim(),
        },
      }),
    );
    formulario.reset();
    setTermos(NENHUM);
    setRegistrada(true);
    await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
  };

  return (
    <form
      aria-labelledby={`${id}-titulo`}
      className="flex max-w-md flex-col gap-3"
      onSubmit={(evento) => {
        const formulario = evento.currentTarget;
        enviar((dados) => registrar(dados, formulario))(evento);
      }}
    >
      <h3 id={`${id}-titulo`} className="font-bold">
        {t("laboratorio.licenca.registrar_titulo")}
      </h3>
      <p className="text-sm text-texto-suave">{t("laboratorio.licenca.registrar_texto")}</p>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("laboratorio.licenca.declaracoes")}</legend>
        {TERMOS.map((termo) => (
          <div key={termo} className="flex items-start gap-2">
            <input
              id={`${id}-${termo}`}
              type="checkbox"
              className="mt-1"
              checked={termos[termo]}
              onChange={(evento) => {
                setTermos({ ...termos, [termo]: evento.target.checked });
              }}
            />
            <label htmlFor={`${id}-${termo}`} className="text-sm">
              {t(`laboratorio.licenca.declarar.${termo}`)}
            </label>
          </div>
        ))}
      </fieldset>
      {TERMOS.some((termo) => !termos[termo]) && (
        <p className="text-sm">
          <Estado tipo="atencao">{t("laboratorio.licenca.incompleta")}</Estado>
        </p>
      )}
      <Campo
        rotulo={t("laboratorio.licenca.vale_de")}
        name="vale_de"
        type="date"
        required
        value={inicio}
        onChange={(evento) => {
          setInicio(evento.target.value);
        }}
      />
      <Campo rotulo={t("laboratorio.licenca.vale_ate")} name="vale_ate" type="date" min={inicio} />
      <Campo
        rotulo={t("laboratorio.licenca.referencia")}
        name="referencia"
        required
        maxLength={200}
        aria-describedby={`${id}-referencia`}
      />
      <p id={`${id}-referencia`} className="text-sm text-texto-suave">
        {t("laboratorio.licenca.referencia_aviso")}
      </p>
      <Alerta>{erro}</Alerta>
      {registrada && (
        <p role="status" className="text-sm">
          {t("laboratorio.licenca.registrada")}
        </p>
      )}
      <div>
        <Botao type="submit" disabled={enviando}>
          {t("laboratorio.licenca.registrar")}
        </Botao>
      </div>
    </form>
  );
}

function ItemLicenca({ licenca, aoAplicar }: { licenca: Licenca; aoAplicar: (videos: number | null) => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  // Data sem hora: o meio-dia evita a troca de dia pelo fuso.
  const dia = (iso: string) => datas.dia(`${iso}T12:00:00`);
  const caminho = { params: { path: { licenca_id: licenca.id } } };
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <p className="font-medium">{licenca.referencia}</p>
      <p className="text-texto-suave">
        {licenca.vale_ate === null
          ? t("laboratorio.licenca.sem_prazo", { de: dia(licenca.vale_de) })
          : t("laboratorio.licenca.validade", { de: dia(licenca.vale_de), ate: dia(licenca.vale_ate) })}
      </p>
      <ul className="flex flex-col gap-1">
        {TERMOS.map((termo) => (
          <li key={termo}>
            <Estado tipo={licenca[termo] ? "sucesso" : "atencao"}>
              {t(`laboratorio.licenca.${licenca[termo] ? "tem" : "falta"}.${termo}`)}
            </Estado>
          </li>
        ))}
      </ul>
      {licenca.retirada_em !== null ? (
        <p>
          <Estado tipo="erro">
            {t("laboratorio.licenca.retirada_em", { data: datas.instante(licenca.retirada_em) })}
          </Estado>
        </p>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Confirmar
            rotulo={t("laboratorio.licenca.aplicar")}
            titulo={t("laboratorio.licenca.aplicar_titulo", { referencia: licenca.referencia })}
            texto={t("laboratorio.licenca.aplicar_texto")}
            acao={async () => {
              aoAplicar(null);
              const { videos } = await exigir(
                cliente.POST("/api/v1/admin/laboratorio/licencas/{licenca_id}/aplicar", caminho),
              );
              aoAplicar(videos);
              await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
            }}
          />
          <Confirmar
            rotulo={t("laboratorio.licenca.retirar")}
            titulo={t("laboratorio.licenca.retirar_titulo", { referencia: licenca.referencia })}
            texto={t("laboratorio.licenca.retirar_texto")}
            acao={async () => {
              await exigir(cliente.POST("/api/v1/admin/laboratorio/licencas/{licenca_id}/retirar", caminho));
              await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
            }}
          />
        </div>
      )}
    </li>
  );
}

/** Licenças da fonte. Não se editam: corrigir ou renovar é registrar outra e aplicá-la aos vídeos. */
export function Licencas({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const id = useId();
  const licencas = useLicencas(fonte.id);
  const [aplicados, setAplicados] = useState<number | null>(null);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.licenca.titulo")}
      </h2>
      {licencas.isPending ? (
        <Carregando />
      ) : licencas.isError ? (
        <FalhaAoCarregar erro={licencas.error} tentar={() => void licencas.refetch()} />
      ) : licencas.data.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.licenca.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {licencas.data.map((licenca) => (
            <ItemLicenca key={licenca.id} licenca={licenca} aoAplicar={setAplicados} />
          ))}
        </ul>
      )}
      {aplicados !== null && (
        <p role="status" className="text-sm">
          {t("laboratorio.licenca.aplicada", { n: aplicados })}
        </p>
      )}
      <RegistrarLicenca fonte={fonte} />
    </section>
  );
}
