/**
 * Portão das fontes de vídeo da POC. Cada fonte nova recebe um token; abrir outra fonte ou parar invalida
 * os tokens anteriores. O laço de `requestVideoFrameCallback` de uma fonte antiga confere o token e para,
 * em vez de continuar a processar quadros com o identificador da fonte errada.
 */
export class SourceGate {
  private current = 0;

  /** Abre uma fonte nova e invalida a anterior. */
  open(): number {
    this.current++;
    return this.current;
  }

  /** Para a fonte atual: nenhum token emitido até aqui continua válido. */
  close(): void {
    this.current++;
  }

  isOpen(token: number): boolean {
    return token === this.current;
  }
}
