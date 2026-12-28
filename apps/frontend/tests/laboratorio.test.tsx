import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { hojeEmSaoPaulo, idDoYoutube, resumir, type Manifesto } from "../src/laboratorio";
import pt from "../src/locales/pt-BR/sistema.json";
import { montarSistema, PERFIL, problema, type Chamada } from "./apoio";
import { hashFalso, WorkerDoHashFalso } from "./hash-falso";

vi.mock("../src/importacao/worker", () => ({ criarWorkerDoHash: () => new WorkerDoHashFalso() }));

const LAB = "/api/v1/admin/laboratorio";
const ADMIN = { status: 200, corpo: { ...PERFIL, administrador: true } };
const F = "10000000-0000-0000-0000-00000000000f";
const L = "20000000-0000-0000-0000-00000000000a";
const V = "30000000-0000-0000-0000-00000000000b";
const ID = "ficticio001";
const ok = (corpo: unknown, status = 200) => ({ status, corpo });

const fonte = (extra: Record<string, unknown> = {}) => ({
  id: F,
  tipo: "youtube",
  nome: "Canal Fictício",
  endereco: "https://canal.example",
  criada_em: "2026-12-27T12:00:00Z",
  ...extra,
});
const licenca = (extra: Record<string, unknown> = {}) => ({
  id: L,
  fonte_id: F,
  permite_treino: true,
  permite_comercial: true,
  vale_de: "2026-01-01",
  vale_ate: null,
  sem_menores: true,
  filmados_autorizaram: true,
  referencia: "pasta Licenças, item 3",
  criada_em: "2026-12-27T12:00:00Z",
  retirada_em: null,
  ...extra,
});
const video = (extra: Record<string, unknown> = {}) => ({
  id: V,
  fonte_id: F,
  licenca_id: L,
  sha256: "ab".repeat(32),
  tamanho_bytes: 3 * 1024 ** 2,
  youtube_id: ID,
  finalidade: "treino",
  criado_em: "2026-12-27T12:00:00Z",
  liberado_em: null,
  retirado_em: null,
  pode_treinar: true,
  motivos: [],
  pode_extrair: true,
  nao_serve: null,
  nao_serve_em: null,
  extracao: null,
  ...extra,
});
const item = (motivos: string[]) => ({
  codigo: V,
  sha256: "ab".repeat(32),
  origem: "youtube",
  licenca: L,
  finalidade: "treino",
  pode_treinar: motivos.length === 0,
  motivos,
  descarte: "depois da revisão dos golpes",
});
const manifesto = (...videos: string[][]) => ({
  versao: "manifesto-laboratorio.v1",
  gerado_em: "2026-12-27T12:00:00Z",
  videos: videos.map(item),
});

const ultimoEnvio = (chamadas: Chamada[]) => chamadas.filter((c) => c.metodo === "POST").at(-1)?.corpo;

describe("laboratório: regras da tela", () => {
  it.each([
    [ID, ID],
    [`  ${ID} `, ID],
    [`https://www.youtube.com/watch?v=${ID}`, ID],
    [`https://www.youtube.com/watch?t=10s&v=${ID}&list=x`, ID],
    [`youtube.com/watch?v=${ID}`, ID],
    [`https://m.youtube.com/watch?v=${ID}`, ID],
    [`https://youtu.be/${ID}?si=abc`, ID],
    [`https://www.youtube.com/shorts/${ID}`, ID],
    [`https://www.youtube.com/live/${ID}?feature=share`, ID],
    [`https://www.youtube.com/embed/${ID}`, ID],
    ["", null],
    ["curto", null],
    ["https://", null],
    ["https://youtu.be/", null],
    ["https://www.youtube.com/@canal", null],
    ["https://www.youtube.com/shorts", null],
    ["https://www.youtube.com/watch?v=curto", null],
    [`https://outro.example/watch?v=${ID}`, null],
    [`https://youtube.com.outro.example/watch?v=${ID}`, null],
  ])("extrai o ID de %j", (texto, esperado) => {
    expect(idDoYoutube(texto)).toBe(esperado);
  });

  it("o dia é o de São Paulo", () => {
    expect(hojeEmSaoPaulo(new Date("2026-12-28T02:59:00Z"))).toBe("2026-12-27");
    expect(hojeEmSaoPaulo(new Date("2026-12-28T03:00:00Z"))).toBe("2026-12-28");
  });

  it("resume os motivos, do mais comum ao menos comum", () => {
    const dados = manifesto([], ["sem-licenca"], ["video-retirado", "sem-licenca"]) as Manifesto;
    expect(resumir(dados)).toEqual({
      total: 3,
      podem: 1,
      motivos: [
        ["sem-licenca", 2],
        ["video-retirado", 1],
      ],
    });
  });
});

describe("laboratório: acesso e página inicial", () => {
  const rotas = {
    "GET /api/v1/me": ADMIN,
    [`GET ${LAB}/fontes`]: ok([]),
    [`GET ${LAB}/manifesto`]: ok(manifesto()),
  };

  it("o administrador abre pelo menu", async () => {
    const { roteador } = await montarSistema(rotas);
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Treinamento do Modelo" }));
    await usuario.click(screen.getByRole("link", { name: "Treinamento de IA" }));
    expect(await screen.findByText("Nenhum canal ou gravação cadastrada.")).toBeInTheDocument();
    expect(await screen.findByText("Nenhum vídeo registrado.")).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/admin/laboratorio");
  });

  it.each(["/admin/laboratorio", `/admin/laboratorio/${F}`])(
    "quem não é administrador vê sem acesso em %s, sem chamar a API",
    async (endereco) => {
      const { chamadas } = await montarSistema(
        { "GET /api/v1/me": { status: 200, corpo: PERFIL } },
        { historico: [endereco] },
      );
      expect(await screen.findByRole("heading", { name: "Sem acesso ao treinamento de IA" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Treinamento do Modelo" })).toBeNull();
      expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
    },
  );

  it("mostra o resumo e baixa o manifesto atual", async () => {
    const usuario = userEvent.setup();
    let baixado: Blob | null = null;
    URL.createObjectURL = vi.fn((blob: Blob) => {
      baixado = blob;
      return "blob:manifesto";
    });
    URL.revokeObjectURL = vi.fn();
    let nome = "";
    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      nome = this.download;
    });
    const novo = manifesto([], [], ["sem-licenca"]);
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/manifesto`]: [
          ok(manifesto([], ["sem-licenca"])),
          problema(503, "banco-nao-configurado"),
          ok(novo),
        ],
      },
      { historico: ["/admin/laboratorio"] },
    );
    expect(await screen.findByText("Podem treinar: 1 de 2")).toBeInTheDocument();
    expect(screen.getByText("O vídeo não tem licença. Vídeos: 1.")).toBeInTheDocument();
    const botao = screen.getByRole("button", { name: "Baixar o manifesto" });
    await usuario.click(botao);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(clique).not.toHaveBeenCalled();
    await usuario.click(botao);
    await waitFor(() => {
      expect(nome).toBe("senpai-manifesto-laboratorio-2026-12-27.json");
    });
    expect(JSON.parse(await (baixado as unknown as Blob).text())).toEqual(novo);
    clique.mockRestore();
  });

  it("cadastra um canal e gravações próprias, e falha com a mensagem do código", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [problema(503, "banco-nao-configurado"), ok([]), ok([fonte()])],
        [`POST ${LAB}/fontes`]: [
          problema(403, "sem-permissao"),
          ok(fonte(), 201),
          ok(fonte({ tipo: "propria", nome: "Treinos" }), 201),
        ],
      },
      { historico: ["/admin/laboratorio"] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    await screen.findByText("Nenhum canal ou gravação cadastrada.");
    await usuario.type(screen.getByLabelText("Nome"), " Canal Fictício ");
    await usuario.type(screen.getByLabelText("Endereço do canal (opcional)"), "https://canal.example");
    const cadastrar = screen.getByRole("button", { name: "Cadastrar" });
    await usuario.click(cadastrar);
    expect(await screen.findByText("Sem permissão para esta ação.")).toBeInTheDocument();
    await usuario.click(cadastrar);
    expect(await screen.findByText("Canal Fictício entrou na lista.")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Canal Fictício" })).toHaveAttribute(
      "href",
      `/admin/laboratorio/${F}`,
    );
    expect(screen.getByLabelText("Nome")).toHaveValue("");
    await usuario.selectOptions(screen.getByLabelText("Tipo"), "propria");
    expect(screen.queryByLabelText("Endereço do canal (opcional)")).toBeNull();
    // O user-event guarda o texto digitado antes do reset do formulário; o clear o esquece.
    await usuario.clear(screen.getByLabelText("Nome"));
    await usuario.type(screen.getByLabelText("Nome"), "Treinos");
    await usuario.click(cadastrar);
    expect(await screen.findByText("Treinos entrou na lista.")).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.corpo)).toEqual([
      { tipo: "youtube", nome: "Canal Fictício", endereco: "https://canal.example" },
      { tipo: "youtube", nome: "Canal Fictício", endereco: "https://canal.example" },
      { tipo: "propria", nome: "Treinos", endereco: null },
    ]);
  });
});

describe("laboratório: página do canal", () => {
  const rotas = {
    "GET /api/v1/me": ADMIN,
    [`GET ${LAB}/fontes`]: ok([fonte()]),
    [`GET ${LAB}/fontes/${F}/licencas`]: ok([licenca()]),
    [`GET ${LAB}/videos`]: ok([]),
  };
  const historico = [`/admin/laboratorio/${F}`];
  const arquivo = new File([new Uint8Array([1, 2, 3])], "luta.mp4", { type: "video/mp4" });

  it("canal que não existe", async () => {
    await montarSistema({ ...rotas, [`GET ${LAB}/fontes`]: ok([]) }, { historico });
    expect(await screen.findByRole("heading", { name: "Canal ou gravação não encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar ao treinamento de IA" })).toHaveAttribute(
      "href",
      "/admin/laboratorio",
    );
  });

  it("corrige o nome e o endereço; o tipo não muda", async () => {
    const usuario = userEvent.setup();
    const certa = fonte({ nome: "Canal Certo", endereco: null });
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [ok([fonte()]), ok([certa])],
        [`PUT ${LAB}/fontes/${F}`]: [problema(503, "banco-nao-configurado"), ok(certa)],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Corrigir" }));
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
    await usuario.click(screen.getByRole("button", { name: "Corrigir" }));
    const formulario = within(screen.getByRole("form", { name: "Corrigir o cadastro" }));
    const nome = formulario.getByLabelText("Nome");
    expect(nome).toHaveValue("Canal Fictício");
    await usuario.clear(nome);
    await usuario.type(nome, " Canal Certo ");
    await usuario.clear(formulario.getByLabelText("Endereço do canal (opcional)"));
    await usuario.click(formulario.getByRole("button", { name: "Salvar" }));
    expect(await formulario.findByRole("alert")).toBeInTheDocument();
    await usuario.click(formulario.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Cadastro corrigido.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Canal Certo" })).toBeInTheDocument();
    expect(chamadas.filter((c) => c.metodo === "PUT").at(-1)?.corpo).toEqual({ nome: "Canal Certo", endereco: null });
  });

  it("gravação própria corrige só o nome", async () => {
    const usuario = userEvent.setup();
    const propria = fonte({ tipo: "propria", endereco: null });
    const { chamadas } = await montarSistema(
      { ...rotas, [`GET ${LAB}/fontes`]: ok([propria]), [`PUT ${LAB}/fontes/${F}`]: ok(propria) },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Corrigir" }));
    expect(screen.queryByLabelText("Endereço do canal (opcional)")).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Cadastro corrigido.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ nome: "Canal Fictício", endereco: null });
  });

  it("apaga com confirmação e volta à lista; com vídeos, explica por que não dá", async () => {
    const usuario = userEvent.setup();
    const { chamadas, roteador } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [ok([fonte()]), ok([])],
        [`GET ${LAB}/manifesto`]: ok(manifesto()),
        [`DELETE ${LAB}/fontes/${F}`]: [problema(409, "fonte-com-videos"), { status: 204 }],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Apagar" }));
    const dialogo = within(screen.getByRole("dialog", { name: 'Apagar "Canal Fictício"?', hidden: true }));
    expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(false);
    const confirmar = dialogo.getByRole("button", { name: "Apagar", hidden: true });
    await usuario.click(confirmar);
    expect(await dialogo.findByText(/^Já houve vídeos registrados aqui/)).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe(`/admin/laboratorio/${F}`);
    await usuario.click(confirmar);
    expect(await screen.findByText("Nenhum canal ou gravação cadastrada.")).toBeInTheDocument();
    expect(roteador.state.location.pathname).toBe("/admin/laboratorio");
  });

  it("cada parte falha e recarrega sozinha", async () => {
    const usuario = userEvent.setup();
    const falha = problema(503, "banco-nao-configurado");
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes`]: [falha, ok([fonte()])],
        [`GET ${LAB}/fontes/${F}/licencas`]: [falha, ok([])],
        [`GET ${LAB}/videos`]: [falha, ok([])],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    for (const [secao, vazio] of [
      ["Licenças", "Nenhuma licença registrada."],
      ["Vídeos", "Nenhum vídeo registrado."],
    ] as const) {
      const regiao = await screen.findByRole("region", { name: secao });
      await usuario.click(await within(regiao).findByRole("button", { name: "Tentar de novo" }));
      expect(await within(regiao).findByText(vazio)).toBeInTheDocument();
    }
  });

  it("registra a licença com tudo desmarcado no começo, com o aviso, e sem trocar o dia das datas", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes/${F}/licencas`]: [
          ok([]),
          ok([licenca({ vale_ate: "2026-12-31", permite_comercial: false, sem_menores: false })]),
        ],
        [`POST ${LAB}/fontes/${F}/licencas`]: [problema(422, "entrada-invalida"), ok(licenca(), 201)],
      },
      { historico },
    );
    const form = await screen.findByRole("form", { name: "Registrar uma licença" });
    const caixas = within(form).getAllByRole("checkbox");
    expect(caixas).toHaveLength(4);
    for (const caixa of caixas) {
      expect(caixa).not.toBeChecked();
    }
    const aviso = "Enquanto faltar um item, os vídeos desta licença ficam bloqueados.";
    expect(within(form).getByText(aviso)).toBeInTheDocument();
    const [treino, comercial, menores, filmados] = caixas;
    for (const caixa of caixas) {
      await usuario.click(caixa);
    }
    expect(within(form).queryByText(aviso)).toBeNull();
    await usuario.click(comercial);
    await usuario.click(menores);
    expect(treino).toBeChecked();
    expect(filmados).toBeChecked();
    const inicio = within(form).getByLabelText("Vale a partir de");
    expect(inicio).toHaveValue(hojeEmSaoPaulo());
    await usuario.clear(inicio);
    await usuario.type(inicio, "2026-01-01");
    await usuario.type(within(form).getByLabelText(/^Último dia de validade/), "2026-12-31");
    await usuario.type(within(form).getByLabelText("Onde está o documento"), "pasta Licenças, item 3");
    const registrar = within(form).getByRole("button", { name: "Registrar a licença" });
    await usuario.click(registrar);
    expect(await within(form).findByRole("alert")).toBeInTheDocument();
    await usuario.click(registrar);
    expect(await within(form).findByText(/^Licença registrada\./)).toBeInTheDocument();
    expect(
      within(form)
        .getAllByRole("checkbox")
        .some((c) => (c as HTMLInputElement).checked),
    ).toBe(false);
    expect(ultimoEnvio(chamadas)).toEqual({
      permite_treino: true,
      permite_comercial: false,
      sem_menores: false,
      filmados_autorizaram: true,
      vale_de: "2026-01-01",
      vale_ate: "2026-12-31",
      referencia: "pasta Licenças, item 3",
    });
    expect(await screen.findByText("Vale de 1 de janeiro de 2026 a 31 de dezembro de 2026.")).toBeInTheDocument();
    expect(screen.getByText("Não permite uso comercial")).toBeInTheDocument();
    expect(screen.getByText("Sem a declaração sobre menores")).toBeInTheDocument();
  });

  it("aplica e retira a licença depois de confirmar, e a retirada fica sem ações", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/fontes/${F}/licencas`]: [
          ok([licenca()]),
          ok([licenca()]),
          ok([licenca({ retirada_em: "2026-12-27T15:00:00Z" })]),
        ],
        [`POST ${LAB}/licencas/${L}/aplicar`]: ok({ videos: 7 }),
        [`POST ${LAB}/licencas/${L}/retirar`]: [problema(409, "licenca-retirada"), ok(licenca())],
      },
      { historico },
    );
    expect(await screen.findByText("Vale a partir de 1 de janeiro de 2026, sem prazo final.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Aplicar aos vídeos" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Aplicar aos vídeos" }));
    expect(await screen.findByText("Vídeos que passaram a usar a licença: 7.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await usuario.click(screen.getByRole("button", { name: "Retirar a licença" }));
    const dialogo = screen.getByRole("dialog");
    expect(within(dialogo).getByText(/não tem volta/)).toBeInTheDocument();
    const confirmar = within(dialogo).getByRole("button", { name: "Retirar a licença" });
    await usuario.click(confirmar);
    expect(await within(dialogo).findByText("Esta licença já foi retirada.")).toBeInTheDocument();
    await usuario.click(confirmar);
    expect(await screen.findByText(/^Retirada em/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aplicar aos vídeos" })).toBeNull();
    // A licença retirada também sai da escolha do vídeo.
    expect(within(screen.getByLabelText("Licença")).getAllByRole("option")).toHaveLength(1);
  });

  describe("registrar vídeo", () => {
    beforeEach(() => {
      hashFalso.reiniciar();
    });

    it("calcula o hash no navegador e envia só o registro", async () => {
      const usuario = userEvent.setup();
      const { chamadas } = await montarSistema(
        {
          ...rotas,
          [`GET ${LAB}/videos`]: [ok([]), ok([video()])],
          [`POST ${LAB}/videos`]: [problema(409, "video-repetido"), ok(video(), 201)],
        },
        { historico },
      );
      const form = await screen.findByRole("form", { name: "Registrar um vídeo" });
      await waitFor(() => {
        expect(within(form).getByLabelText("Licença")).toHaveValue(L);
      });
      await usuario.upload(within(form).getByLabelText("Arquivo do vídeo"), arquivo);
      const link = within(form).getByLabelText("Link do vídeo no YouTube ou ID");
      const registrar = within(form).getByRole("button", { name: "Registrar o vídeo" });
      await usuario.type(link, "https://outro.example/x");
      await usuario.click(registrar);
      expect(await within(form).findByText(/^Este não é o link de um vídeo/)).toBeInTheDocument();
      expect(hashFalso.lidos).toEqual([]);
      await usuario.clear(link);
      await usuario.type(link, `https://youtu.be/${ID}`);
      await usuario.click(registrar);
      expect(await within(form).findByText("Este vídeo já está registrado.")).toBeInTheDocument();
      await usuario.click(registrar);
      expect(await within(form).findByText("Vídeo registrado.")).toBeInTheDocument();
      expect(ultimoEnvio(chamadas)).toEqual({
        fonte_id: F,
        licenca_id: L,
        // SHA-256 dos bytes 1, 2 e 3.
        sha256: "039058c6f2c0cb492c533b0a4d14ef77cc0f78abccced5287d84a1a2011cfb81",
        tamanho_bytes: 3,
        youtube_id: ID,
        finalidade: "treino",
      });
      expect(await screen.findByText("Pode treinar")).toBeInTheDocument();
      expect(screen.getByText(/3,0 MB/)).toBeInTheDocument();
      expect(screen.getByText("Licença: pasta Licenças, item 3")).toBeInTheDocument();
    });

    it("gravação própria não pede o link e aceita ficar sem licença", async () => {
      const usuario = userEvent.setup();
      const { chamadas } = await montarSistema(
        {
          ...rotas,
          [`GET ${LAB}/fontes`]: ok([fonte({ tipo: "propria", endereco: null })]),
          [`GET ${LAB}/fontes/${F}/licencas`]: ok([]),
          [`POST ${LAB}/videos`]: ok(video(), 201),
        },
        { historico },
      );
      const form = await screen.findByRole("form", { name: "Registrar um vídeo" });
      expect(within(form).queryByLabelText("Link do vídeo no YouTube ou ID")).toBeNull();
      await usuario.upload(within(form).getByLabelText("Arquivo do vídeo"), arquivo);
      await usuario.selectOptions(within(form).getByLabelText("Finalidade"), "referencia");
      await usuario.click(within(form).getByRole("button", { name: "Registrar o vídeo" }));
      await within(form).findByText("Vídeo registrado.");
      expect(ultimoEnvio(chamadas)).toMatchObject({
        licenca_id: null,
        youtube_id: null,
        finalidade: "referencia",
      });
    });

    it.each([
      ["vazio", () => new File([], "luta.mp4", { type: "video/mp4" }), /^Escolha um arquivo/],
      ["ilegível", () => arquivo, /^O navegador não conseguiu ler/],
    ])("recusa o arquivo %s sem chamar a API", async (caso, criar, mensagem) => {
      const usuario = userEvent.setup();
      if (caso === "ilegível") {
        hashFalso.ilegiveis.add("luta.mp4");
      }
      const { chamadas } = await montarSistema(rotas, { historico });
      const form = await screen.findByRole("form", { name: "Registrar um vídeo" });
      await usuario.upload(within(form).getByLabelText("Arquivo do vídeo"), criar());
      await usuario.type(within(form).getByLabelText("Link do vídeo no YouTube ou ID"), ID);
      await usuario.click(within(form).getByRole("button", { name: "Registrar o vídeo" }));
      expect(await within(form).findByRole("alert")).toHaveTextContent(mensagem);
      expect(chamadas.some((c) => c.metodo === "POST")).toBe(false);
    });
  });

  it("todo motivo do contrato tem texto e aparece no vídeo", async () => {
    const motivos = Object.keys(pt.laboratorio.motivos);
    expect(motivos).toHaveLength(12);
    await montarSistema(
      { ...rotas, [`GET ${LAB}/videos`]: ok([video({ pode_treinar: false, motivos })]) },
      { historico },
    );
    expect(await screen.findByText("Não pode treinar")).toBeInTheDocument();
    for (const texto of Object.values(pt.laboratorio.motivos)) {
      expect(screen.getByText(texto)).toBeInTheDocument();
    }
  });

  it("libera o vídeo da lista antiga e retira o vídeo, com confirmação", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: [
          ok([video({ pode_treinar: false, motivos: ["bloqueado-no-legado"] })]),
          ok([video({ liberado_em: "2026-12-27T13:00:00Z" })]),
          ok([
            video({
              youtube_id: null,
              retirado_em: "2026-12-27T14:00:00Z",
              pode_treinar: false,
              motivos: ["video-retirado"],
            }),
          ]),
        ],
        [`POST ${LAB}/videos/${V}/liberar`]: ok(video()),
        [`POST ${LAB}/videos/${V}/retirar`]: ok(video()),
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Confirmar a licença deste vídeo" }));
    await usuario.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Confirmar a licença deste vídeo" }),
    );
    expect(await screen.findByText("Pode treinar")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmar a licença deste vídeo" })).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Retirar o vídeo" }));
    const dialogo = screen.getByRole("dialog", { name: `Retirar o vídeo ${ID}?` });
    expect(within(dialogo).getByText(/as poses extraídas dele são apagadas/)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Retirar o vídeo" }));
    expect(await screen.findByText("O vídeo foi retirado.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retirar o vídeo" })).toBeNull();
    expect(chamadas.filter((c) => c.metodo === "POST").map((c) => c.caminho)).toEqual([
      `${LAB}/videos/${V}/liberar`,
      `${LAB}/videos/${V}/retirar`,
    ]);
  });

  it("marca que o vídeo não serve, com o motivo, e desfaz", async () => {
    const usuario = userEvent.setup();
    const marcado = video({
      pode_treinar: false,
      motivos: ["nao-serve"],
      pode_extrair: false,
      nao_serve: "camera-lenta",
      nao_serve_em: "2026-12-28T12:00:00Z",
    });
    const { chamadas } = await montarSistema(
      {
        ...rotas,
        [`GET ${LAB}/videos`]: [ok([video()]), ok([marcado]), ok([video()])],
        [`PUT ${LAB}/videos/${V}/nao-serve`]: ok(marcado),
        [`DELETE ${LAB}/videos/${V}/nao-serve`]: [problema(503, "banco-nao-configurado"), ok(video())],
      },
      { historico },
    );
    await usuario.click(await screen.findByRole("button", { name: "Não serve" }));
    const dialogo = screen.getByRole("dialog", { name: `Marcar que o vídeo ${ID} não serve?` });
    const porque = within(dialogo).getByLabelText("Por quê");
    expect(
      within(porque)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(Object.values(pt.laboratorio.nao_serve));
    await usuario.selectOptions(porque, "tem câmera lenta");
    await usuario.click(within(dialogo).getByRole("button", { name: "Não serve" }));
    expect(await screen.findByText("Não serve: tem câmera lenta.")).toBeInTheDocument();
    expect(chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ motivo: "camera-lenta" });
    const desfazer = screen.getByRole("button", { name: 'Desfazer o "não serve"' });
    await usuario.click(desfazer);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.click(desfazer);
    expect(await screen.findByText("Pode treinar")).toBeInTheDocument();
    expect(screen.queryByText("Não serve: tem câmera lenta.")).toBeNull();
  });

  it("pagina pelo cursor da API", async () => {
    const pagina = Array.from({ length: 50 }, (_, i) =>
      video({ id: `v${String(i)}`, youtube_id: `ficticio${String(i + 100)}` }),
    );
    const { chamadas } = await montarSistema(
      { ...rotas, [`GET ${LAB}/videos`]: [ok(pagina), ok([video({ id: "ultimo", youtube_id: "ficticio999" })])] },
      { historico },
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Mais antigos" }));
    expect(await screen.findByText("ficticio999")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mais antigos" })).toBeNull();
    const consultas = chamadas.filter((c) => c.caminho === `${LAB}/videos`).map((c) => new URLSearchParams(c.consulta));
    expect([consultas[0].get("fonte_id"), consultas[0].get("limite")]).toEqual([F, "50"]);
    expect([consultas[1].get("antes"), consultas[1].get("antes_id")]).toEqual(["2026-12-27T12:00:00Z", "v49"]);
  });
});
