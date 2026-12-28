/**
 * Acesso à pasta de vídeos pelo navegador (F09, plano de 2026-12-28). O Edge e o Chrome deixam guardar a pasta
 * escolhida (só neste navegador, no IndexedDB) e lê-la de novo em outra visita; o navegador pode pedir uma nova
 * permissão. Os outros navegadores usam o seletor comum, e a pasta é escolhida a cada visita.
 */
type Permissao = "granted" | "denied" | "prompt";

/** O que se usa do `FileSystemDirectoryHandle`; as partes assíncronas não estão nos tipos do TypeScript. */
export interface Pasta {
  readonly kind: "directory";
  readonly name: string;
  values(): AsyncIterable<Pasta | ArquivoDaPasta>;
  queryPermission?: (opcoes: { mode: "read" }) => Promise<Permissao>;
  requestPermission?: (opcoes: { mode: "read" }) => Promise<Permissao>;
}

interface ArquivoDaPasta {
  readonly kind: "file";
  readonly name: string;
  getFile(): Promise<File>;
}

type Seletor = (opcoes: { id: string; mode: "read" }) => Promise<Pasta>;

const BANCO = "senpai-laboratorio";
const TABELA = "pasta";
const CHAVE = "atual";

const seletor = () => (window as unknown as { showDirectoryPicker?: Seletor }).showDirectoryPicker;

export const temSeletor = (): boolean => typeof seletor() === "function";

/** A pasta escolhida, ou `null` se a pessoa desistiu. */
export async function escolherPasta(): Promise<Pasta | null> {
  try {
    return (await seletor()?.call(window, { id: "senpai-treino", mode: "read" })) ?? null;
  } catch (erro) {
    if (erro instanceof DOMException && erro.name === "AbortError") {
      return null;
    }
    throw erro;
  }
}

function pedir<T>(pedido: IDBRequest<T>): Promise<T> {
  return new Promise((pronto, falha) => {
    pedido.onsuccess = () => {
      pronto(pedido.result);
    };
    pedido.onerror = () => {
      falha(pedido.error ?? new Error("IndexedDB"));
    };
  });
}

async function naTabela<T>(modo: IDBTransactionMode, acao: (tabela: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const abertura = indexedDB.open(BANCO, 1);
  abertura.onupgradeneeded = () => {
    abertura.result.createObjectStore(TABELA);
  };
  const banco = await pedir(abertura);
  try {
    return await pedir(acao(banco.transaction(TABELA, modo).objectStore(TABELA)));
  } finally {
    banco.close();
  }
}

/** Guarda a pasta para a próxima visita; se o navegador não deixar, ela só não é lembrada. */
export async function guardarPasta(pasta: Pasta): Promise<void> {
  try {
    await naTabela("readwrite", (tabela) => tabela.put(pasta, CHAVE));
  } catch {
    // Navegação privada ou armazenamento bloqueado.
  }
}

export async function pastaGuardada(): Promise<Pasta | null> {
  try {
    return ((await naTabela("readonly", (tabela) => tabela.get(CHAVE))) as Pasta | undefined) ?? null;
  } catch {
    return null;
  }
}

export async function esquecerPasta(): Promise<void> {
  try {
    await naTabela("readwrite", (tabela) => tabela.delete(CHAVE));
  } catch {
    // Não havia nada guardado.
  }
}

/** Se dá para ler a pasta. Pedir a permissão só funciona a partir de um clique. */
export async function podeLer(pasta: Pasta, comPedido: boolean): Promise<boolean> {
  try {
    const situacao = (await pasta.queryPermission?.({ mode: "read" })) ?? "granted";
    if (situacao === "granted" || !comPedido) {
      return situacao === "granted";
    }
    return (await pasta.requestPermission?.({ mode: "read" })) === "granted";
  } catch {
    return false;
  }
}

/** Todos os arquivos, com as subpastas. Cada um leva o caminho, como no seletor comum. */
export async function arquivosDaPasta(pasta: Pasta, caminho = pasta.name): Promise<File[]> {
  const arquivos: File[] = [];
  for await (const item of pasta.values()) {
    const doItem = `${caminho}/${item.name}`;
    if (item.kind === "directory") {
      arquivos.push(...(await arquivosDaPasta(item, doItem)));
    } else {
      arquivos.push(Object.defineProperty(await item.getFile(), "webkitRelativePath", { value: doItem }));
    }
  }
  return arquivos;
}
