/**
 * Endereço RTSP da conexão direta (F08-08e, #244; decisões P5 a P7): a tela pede IP, porta, caminho, usuário e senha
 * em campos separados, e o backend recebe um endereço só. Aqui ficam a separação de um endereço colado e a montagem,
 * com os símbolos do usuário e da senha codificados. A palavra final sobre o endereço é do backend.
 */

export interface CamposRtsp {
  ip: string;
  porta: string;
  caminho: string;
  usuario: string;
  senha: string;
}

/** A porta e o caminho do app SenpAI Camera; numa câmera IP, a porta costuma ser a 554. */
export const PORTA_APP = "8554";
export const CAMINHO_APP = "/live";
const PORTA_RTSP = "554";

export type FalhaRtsp = "ip" | "porta" | "caminho" | "acesso";

export const pareceEndereco = (texto: string) => /^\s*rtsp:\/\//i.test(texto);

/** `%XX` de volta ao símbolo; um `%` solto fica como está. */
function decodificar(texto: string): string {
  try {
    return decodeURIComponent(texto);
  } catch {
    return texto;
  }
}

/**
 * Separa um endereço `rtsp://…` nos campos, ou devolve `null` se não der. O último `@` divide o acesso do IP, para
 * aceitar uma senha colada com símbolos sem codificar.
 */
export function separarEndereco(texto: string): CamposRtsp | null {
  const partes = /^rtsp:\/\/(?:(.*)@)?([^/?@:]+)(?::(\d+))?([/?].*)?$/i.exec(texto.trim());
  if (partes === null) {
    return null;
  }
  const [, acesso = "", ip = "", porta = PORTA_RTSP, caminho = ""] = partes;
  const [usuario = "", ...senha] = acesso.split(":");
  return { ip, porta, caminho, usuario: decodificar(usuario), senha: decodificar(senha.join(":")) };
}

function ipValido(ip: string): boolean {
  const partes = ip.split(".");
  return partes.length === 4 && partes.every((parte) => /^(?:0|[1-9]\d{0,2})$/.test(parte) && Number(parte) <= 255);
}

function portaValida(porta: string): boolean {
  const numero = /^\d{1,5}$/.test(porta) ? Number(porta) : 0;
  return numero === Number(PORTA_RTSP) || (numero >= 1024 && numero <= 65535);
}

/** O endereço para o backend, ou o primeiro campo a corrigir. Usuário e senha são opcionais: os dois ou nenhum (P6). */
export function montarEndereco(campos: CamposRtsp): { endereco: string } | { falha: FalhaRtsp } {
  const ip = campos.ip.trim();
  const porta = campos.porta.trim();
  const usuario = campos.usuario.trim();
  const digitado = campos.caminho.trim();
  const caminho = digitado === "" || /^[/?]/.test(digitado) ? digitado : `/${digitado}`;
  if (!ipValido(ip)) {
    return { falha: "ip" };
  }
  if (!portaValida(porta)) {
    return { falha: "porta" };
  }
  if (!/^(?:\/[A-Za-z0-9._~-]*)*(?:\?[A-Za-z0-9._~=&-]+)?$/.test(caminho) || caminho.length > 200) {
    return { falha: "caminho" };
  }
  if (usuario === "" && campos.senha === "") {
    return { endereco: `rtsp://${ip}:${porta}${caminho}` };
  }
  if (usuario === "" || campos.senha === "") {
    return { falha: "acesso" };
  }
  const acesso = `${encodeURIComponent(usuario)}:${encodeURIComponent(campos.senha)}`;
  return { endereco: `rtsp://${acesso}@${ip}:${porta}${caminho}` };
}
