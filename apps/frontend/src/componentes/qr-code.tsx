import QRCode from "qrcode";
import { useEffect, useState } from "react";

/**
 * QR code gerado no navegador, sem serviço externo (decisão AA7). Fica preto sobre branco nos dois temas, para os
 * aplicativos autenticadores lerem.
 */
export function QrCode({ texto, rotulo }: { texto: string; rotulo: string }) {
  const [imagem, setImagem] = useState<string | null>(null);

  useEffect(() => {
    let ativo = true;
    void QRCode.toString(texto, { type: "svg", margin: 2, errorCorrectionLevel: "M" }).then((svg) => {
      if (ativo) {
        setImagem(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`);
      }
    });
    return () => {
      ativo = false;
    };
  }, [texto]);

  if (imagem === null) {
    return <div aria-busy="true" className="size-48 rounded-md bg-white" />;
  }
  return <img src={imagem} alt={rotulo} width={192} height={192} className="size-48 rounded-md bg-white" />;
}
