/** Cria o worker real do hash. Fica à parte para os testes trocarem só este módulo: o jsdom não roda workers. */
import WorkerDoHash from "./hash.worker?worker";

export const criarWorkerDoHash = (): Worker => new WorkerDoHash();
