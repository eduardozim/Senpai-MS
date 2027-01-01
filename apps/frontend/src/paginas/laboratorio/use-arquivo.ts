import { useEffect, type RefObject } from "react";

/** Toca o arquivo da pasta no elemento de vídeo (LO10): ele não sai do computador. */
export function useArquivo(video: RefObject<HTMLVideoElement | null>, arquivo: File): void {
  useEffect(() => {
    const elemento = video.current;
    const endereco = URL.createObjectURL(arquivo);
    elemento?.setAttribute("src", endereco);
    return () => {
      elemento?.removeAttribute("src");
      URL.revokeObjectURL(endereco);
    };
  }, [video, arquivo]);
}
