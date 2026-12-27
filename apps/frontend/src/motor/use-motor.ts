/**
 * Estado do motor de pose na página (F07-05a, #147; decisões DD2 e DD5): baixa e confere o modelo, abre o worker,
 * acompanha o modo e as trocas (WebGPU → CPU, dispositivo perdido) e encerra o worker ao sair da tela.
 */
import type { EngineEvent, GpuInfo, Mode, PoseWorkerClient } from "@senpai/browser-engine";
import { useCallback, useEffect, useRef, useState } from "react";

import type { ModeloConfig } from "../config";
import { baixarModelo, ErroModelo, type Progresso } from "./modelo";
import { abrirMotor, falhaDaAbertura, type CriarWorker } from "./motor";
import { criarWorker as criarWorkerReal } from "./worker";

export type FalhaMotor = "download" | "divergente" | "abertura" | "parado" | "execucao";

export type EstadoMotor =
  | { fase: "parado" }
  | { fase: "baixando"; progresso: Progresso }
  | { fase: "abrindo" }
  | { fase: "pronto"; modo: Mode; gpu: GpuInfo | null; motivo: string | null; avisos: string[] }
  | { fase: "falha"; falha: FalhaMotor; detalhe: string };

const detalheDe = (erro: unknown) => (erro instanceof Error ? erro.message : String(erro));

export function useMotor(modelo: ModeloConfig | undefined, criarWorker: CriarWorker = criarWorkerReal) {
  const [estado, setEstado] = useState<EstadoMotor>({ fase: "parado" });
  const cliente = useRef<PoseWorkerClient | null>(null);
  const geracao = useRef(0);

  const encerrar = useCallback(async () => {
    geracao.current += 1;
    const atual = cliente.current;
    cliente.current = null;
    setEstado({ fase: "parado" });
    if (atual !== null) {
      await atual.close().catch(() => undefined);
    }
  }, []);

  useEffect(
    () => () => {
      geracao.current += 1;
      void cliente.current?.close().catch(() => undefined);
      cliente.current = null;
    },
    [],
  );

  const aoEvento = useCallback((evento: EngineEvent) => {
    setEstado((anterior) => {
      if (anterior.fase !== "pronto") {
        return anterior;
      }
      switch (evento.type) {
        case "fallback":
          return { ...anterior, modo: evento.to, gpu: null, motivo: evento.reason };
        case "failed":
          return { fase: "falha", falha: "execucao", detalhe: evento.reason };
        default:
          return { ...anterior, avisos: [...anterior.avisos, evento.reason] };
      }
    });
  }, []);

  const preparar = useCallback(async () => {
    if (modelo === undefined || cliente.current !== null) {
      return;
    }
    const minha = ++geracao.current;
    const vale = () => geracao.current === minha;
    setEstado({ fase: "baixando", progresso: { recebidos: 0, total: null } });
    let bytes: ArrayBuffer;
    try {
      bytes = await baixarModelo(modelo, {
        progresso: (progresso) => {
          if (vale()) {
            setEstado({ fase: "baixando", progresso });
          }
        },
      });
    } catch (erro) {
      if (vale()) {
        const falha = erro instanceof ErroModelo ? erro.motivo : "download";
        setEstado({ fase: "falha", falha, detalhe: detalheDe(erro) });
      }
      return;
    }
    if (!vale()) {
      return;
    }
    setEstado({ fase: "abrindo" });
    try {
      const aberto = await abrirMotor(modelo, bytes, criarWorker, aoEvento);
      if (!vale()) {
        await aberto.cliente.close().catch(() => undefined);
        return;
      }
      cliente.current = aberto.cliente;
      const { mode, gpu, fallbackReason } = aberto.pronto;
      setEstado({ fase: "pronto", modo: mode, gpu, motivo: fallbackReason, avisos: [] });
    } catch (erro) {
      if (vale()) {
        setEstado({ fase: "falha", falha: falhaDaAbertura(erro), detalhe: detalheDe(erro) });
      }
    }
  }, [modelo, criarWorker, aoEvento]);

  return { estado, preparar, encerrar, cliente };
}
