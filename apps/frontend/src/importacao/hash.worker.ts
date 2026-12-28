/** Web Worker do hash (LF4): um por arquivo, para a página não travar e o cancelamento ser só encerrá-lo. */
import { calcular, type RespostaHash } from "./calcular";

const responder = (resposta: RespostaHash) => {
  postMessage(resposta);
};

addEventListener("message", (evento: MessageEvent<Blob>) => {
  calcular(evento.data, (bytes) => {
    responder({ bytes });
  }).then(
    (sha256) => {
      responder({ sha256 });
    },
    () => {
      responder({ falha: true });
    },
  );
});
