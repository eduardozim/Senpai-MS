import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { type Chamada, montarSistema, PERFIL, problema } from "./apoio";

const A = "10000000-0000-0000-0000-00000000000a";
const ALUNO = "20000000-0000-0000-0000-000000000002";
const OUTRO = "20000000-0000-0000-0000-000000000003";

const perfil = (...papeis: string[]) => ({
  ...PERFIL,
  vinculos: papeis.map((papel) => ({
    id: `v-${papel}`,
    dojo_id: A,
    dojo_nome: "Dojo Alfa",
    papel,
    desde: "2026-12-01T10:00:00Z",
  })),
});
const ME = (...papeis: string[]) => ({ status: 200, corpo: perfil(...papeis) });
const DOJO = (...papeis: string[]) => ({
  status: 200,
  corpo: { id: A, nome: "Dojo Alfa", criado_em: "2026-11-01T10:00:00Z", meus_papeis: papeis },
});
const base = (...papeis: string[]) => ({
  "GET /api/v1/me": ME(...papeis),
  [`GET /api/v1/dojos/${A}`]: DOJO(...papeis),
});

const atividade = (id: string, extra: Record<string, unknown> = {}) => ({
  id,
  titulo: `Atividade ${id}`,
  descricao: null,
  data: null,
  criada_por: PERFIL.id,
  autor_nome: "Pessoa Teste",
  criada_em: "2026-12-10T10:00:00Z",
  cancelada_em: null,
  ...extra,
});

const meta = (id: string, extra: Record<string, unknown> = {}) => ({
  id,
  kendoca_id: ALUNO,
  professor_id: PERFIL.id,
  professor_nome: "Pessoa Teste",
  titulo: `Meta ${id}`,
  descricao: null,
  prazo: null,
  situacao: "aberta",
  criada_em: "2026-12-10T10:00:00Z",
  encerrada_em: null,
  ...extra,
});

const parecer = (id: string, extra: Record<string, unknown> = {}) => ({
  id,
  kendoca_id: ALUNO,
  autor_id: PERFIL.id,
  autor_nome: "Sensei",
  tipo: "feedback",
  texto: `Texto ${id}`,
  sessao_id: null,
  analise_id: null,
  criada_em: "2026-12-10T10:00:00Z",
  ...extra,
});

const RECEBIDOS = {
  [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: {
    status: 200,
    corpo: [
      {
        id: "c1",
        pessoa: { id: ALUNO, nome: "Aluno Um", graduacao: null },
        videos: false,
        concedido_em: "2026-12-02T10:00:00Z",
        revogado_em: null,
      },
    ],
  },
};

afterEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});

describe("abas de ensino", () => {
  it("o administrador sem vínculo não vê as abas de ensino", async () => {
    await montarSistema(
      {
        "GET /api/v1/me": { status: 200, corpo: { ...PERFIL, administrador: true } },
        [`GET /api/v1/dojos/${A}`]: DOJO(),
      },
      { historico: [`/dojo/${A}`] },
    );
    const secoes = await screen.findByRole("navigation", { name: "Seções do dojo" });
    expect(within(secoes).queryByRole("link", { name: "Atividades" })).toBeNull();
    expect(within(secoes).getByRole("link", { name: "Auditoria" })).toBeInTheDocument();
  });
});

describe("atividades", () => {
  it("o professor cria e cancela a própria; não cancela a de outro; pagina", async () => {
    const usuario = userEvent.setup();
    const primeira = Array.from({ length: 50 }, (_, i) =>
      atividade(`a${String(i)}`, i === 1 ? { criada_por: OUTRO } : {}),
    );
    const { chamadas } = await montarSistema(
      {
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/atividades`]: ({ consulta }: Chamada) =>
          consulta?.includes("antes=") === true
            ? { status: 200, corpo: [atividade("ultima", { data: "2026-12-20", descricao: "Levar bokken" })] }
            : { status: 200, corpo: primeira },
        [`POST /api/v1/dojos/${A}/atividades`]: [
          problema(422, "requisicao-invalida"),
          { status: 201, corpo: atividade("nova") },
        ],
        [`DELETE /api/v1/dojos/${A}/atividades/a0`]: { status: 204 },
      },
      { historico: [`/dojo/${A}/atividades`] },
    );
    expect(await screen.findByText("Atividade a0")).toBeInTheDocument();
    const itens = screen
      .getAllByRole("listitem")
      .filter((item) => within(item).queryByText(/^Atividade a\d+$/) !== null);
    expect(within(itens[0]).getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
    expect(within(itens[1]).queryByRole("button", { name: "Cancelar" })).toBeNull();

    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("Levar bokken")).toBeInTheDocument();
    expect(screen.getByText(/^Para .+\. Por Pessoa Teste/)).toBeInTheDocument();
    expect(chamadas.some((c) => c.metodo === "GET" && c.consulta?.includes("antes=2026-12-10") === true)).toBe(true);

    await usuario.type(screen.getByLabelText("Título"), "Treino de kirikaeshi");
    await usuario.type(screen.getByLabelText("Descrição (opcional)"), "  ");
    await usuario.click(screen.getByRole("button", { name: "Criar a atividade" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await usuario.type(screen.getByLabelText("Data (opcional)"), "2026-12-24");
    await usuario.click(screen.getByRole("button", { name: "Criar a atividade" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Título")).toHaveValue("");
    });
    const posts = chamadas.filter((c) => c.metodo === "POST");
    expect(posts.at(0)?.corpo).toEqual({ titulo: "Treino de kirikaeshi", descricao: null, data: null });
    expect(posts.at(1)?.corpo).toEqual({ titulo: "Treino de kirikaeshi", descricao: null, data: "2026-12-24" });

    await usuario.click(within(itens[0]).getByRole("button", { name: "Cancelar" }));
    const dialogo = screen.getByRole("dialog");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => {
      expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(true);
    });
  });

  it("o kendoca só lê; a atividade cancelada aparece marcada", async () => {
    await montarSistema(
      {
        ...base("kendoca"),
        [`GET /api/v1/dojos/${A}/atividades`]: {
          status: 200,
          corpo: [atividade("x", { cancelada_em: "2026-12-11T10:00:00Z", descricao: "Detalhe" })],
        },
      },
      { historico: [`/dojo/${A}/atividades`] },
    );
    expect(await screen.findByText(/^Cancelada em/)).toBeInTheDocument();
    expect(screen.getByText("Detalhe")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Criar a atividade" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Cancelar" })).toBeNull();
  });

  it("o gestor cancela a atividade de outra pessoa", async () => {
    await montarSistema(
      {
        ...base("gestor"),
        [`GET /api/v1/dojos/${A}/atividades`]: [{ status: 200, corpo: [atividade("y", { criada_por: OUTRO })] }],
      },
      { historico: [`/dojo/${A}/atividades`] },
    );
    expect(await screen.findByRole("button", { name: "Cancelar" })).toBeInTheDocument();
  });

  it("lista vazia e falha ao carregar", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base("kendoca"),
        [`GET /api/v1/dojos/${A}/atividades`]: [problema(500, "erro-interno"), { status: 200, corpo: [] }],
      },
      { historico: [`/dojo/${A}/atividades`] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhuma atividade ainda.")).toBeInTheDocument();
  });
});

describe("metas", () => {
  it("o kendoca vê as próprias metas, sem ações", async () => {
    const { chamadas } = await montarSistema(
      {
        ...base("kendoca"),
        [`GET /api/v1/dojos/${A}/metas`]: {
          status: 200,
          corpo: [meta("m1", { situacao: "concluida", prazo: "2027-01-10", descricao: "Detalhe da meta" })],
        },
      },
      { historico: [`/dojo/${A}/metas`] },
    );
    expect(await screen.findByRole("heading", { name: "Suas metas" })).toBeInTheDocument();
    expect(await screen.findByText(/^Concluída\. Por Pessoa Teste/)).toBeInTheDocument();
    expect(screen.getByText(/^Prazo:/)).toBeInTheDocument();
    expect(screen.getByText("Detalhe da meta")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Concluir" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Metas dos alunos" })).toBeNull();
    expect(chamadas.find((c) => c.caminho.endsWith("/metas"))?.consulta ?? "").not.toContain("kendoca_id");
  });

  it("o professor escolhe o aluno, cria a meta e conclui a sua; não encerra a de outro professor", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base("professor"),
        ...RECEBIDOS,
        [`GET /api/v1/dojos/${A}/metas`]: {
          status: 200,
          corpo: [meta("m1"), meta("m2", { professor_id: OUTRO, professor_nome: "Outro" })],
        },
        [`POST /api/v1/dojos/${A}/kendocas/${ALUNO}/metas`]: { status: 201, corpo: meta("m3") },
        [`PATCH /api/v1/dojos/${A}/metas/m1`]: [
          problema(409, "meta-encerrada"),
          { status: 200, corpo: meta("m1", { situacao: "concluida" }) },
        ],
      },
      { historico: [`/dojo/${A}/metas`] },
    );
    expect(screen.queryByRole("heading", { name: "Suas metas" })).toBeNull();
    await usuario.selectOptions(await screen.findByLabelText("Aluno"), ALUNO);
    expect(await screen.findByText("Meta m1")).toBeInTheDocument();
    expect(chamadas.find((c) => c.caminho.endsWith("/metas") && c.metodo === "GET")?.consulta).toContain(
      `kendoca_id=${ALUNO}`,
    );
    expect(screen.getAllByRole("button", { name: "Concluir" })).toHaveLength(1);

    await usuario.type(screen.getByLabelText("Título"), "Melhorar o men");
    await usuario.type(screen.getByLabelText("Descrição (opcional)"), "Foco no zanshin");
    await usuario.type(screen.getByLabelText("Prazo (opcional)"), "2027-02-01");
    await usuario.click(screen.getByRole("button", { name: "Criar a meta" }));
    await waitFor(() => {
      expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({
        titulo: "Melhorar o men",
        descricao: "Foco no zanshin",
        prazo: "2027-02-01",
      });
    });

    await usuario.click(screen.getByRole("button", { name: "Concluir" }));
    const dialogo = screen.getByRole("dialog");
    await usuario.click(within(dialogo).getByRole("button", { name: "Concluir" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Concluir" }));
    await waitFor(() => {
      expect(chamadas.filter((c) => c.metodo === "PATCH").at(-1)?.corpo).toEqual({ situacao: "concluida" });
    });
  });

  it("o professor cancela a meta sem descrição nem prazo", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base("professor"),
        ...RECEBIDOS,
        [`GET /api/v1/dojos/${A}/metas`]: { status: 200, corpo: [meta("m1")] },
        [`POST /api/v1/dojos/${A}/kendocas/${ALUNO}/metas`]: { status: 201, corpo: meta("m3") },
        [`PATCH /api/v1/dojos/${A}/metas/m1`]: { status: 200, corpo: meta("m1", { situacao: "cancelada" }) },
      },
      { historico: [`/dojo/${A}/metas`] },
    );
    await usuario.selectOptions(await screen.findByLabelText("Aluno"), ALUNO);
    await usuario.type(await screen.findByLabelText("Título"), "Só título");
    await usuario.click(screen.getByRole("button", { name: "Criar a meta" }));
    await waitFor(() => {
      expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({
        titulo: "Só título",
        descricao: null,
        prazo: null,
      });
    });
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => {
      expect(chamadas.find((c) => c.metodo === "PATCH")?.corpo).toEqual({ situacao: "cancelada" });
    });
  });

  it("o gestor só lê as metas do aluno; falha ao carregar as próprias", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base("gestor", "kendoca"),
        ...RECEBIDOS,
        [`GET /api/v1/dojos/${A}/metas`]: [problema(500, "erro-interno"), { status: 200, corpo: [] }],
      },
      { historico: [`/dojo/${A}/metas`] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhuma meta.")).toBeInTheDocument();
    await usuario.selectOptions(screen.getByLabelText("Aluno"), ALUNO);
    expect(await screen.findAllByText("Nenhuma meta.")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Criar a meta" })).toBeNull();
  });

  it("sem alunos explica e a falha dos compartilhamentos pode ser repetida", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base("professor"),
        [`GET /api/v1/dojos/${A}/compartilhamentos/recebidos`]: [
          problema(500, "erro-interno"),
          { status: 200, corpo: [] },
        ],
      },
      { historico: [`/dojo/${A}/metas`] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText(/^Nenhum aluno compartilhou dados com você/)).toBeInTheDocument();
  });
});

describe("pareceres", () => {
  it("o professor revisa a prévia, confirma e envia; o texto vazio não envia", async () => {
    const usuario = userEvent.setup();
    const { chamadas } = await montarSistema(
      {
        ...base("professor"),
        ...RECEBIDOS,
        [`GET /api/v1/dojos/${A}/pareceres`]: { status: 200, corpo: [parecer("p1", { tipo: "avaliacao" })] },
        [`POST /api/v1/dojos/${A}/kendocas/${ALUNO}/pareceres`]: [
          problema(422, "ligacao-invalida"),
          { status: 201, corpo: parecer("p2") },
        ],
      },
      { historico: [`/dojo/${A}/pareceres`] },
    );
    await usuario.selectOptions(await screen.findByLabelText("Aluno"), ALUNO);
    expect(await screen.findByText(/^Avaliação de Sensei/)).toBeInTheDocument();
    expect(screen.getByText("Texto p1")).toBeInTheDocument();

    const enviar = screen.getByRole("button", { name: "Enviar o parecer" });
    expect(enviar).toBeDisabled();
    await usuario.selectOptions(screen.getByLabelText("Tipo"), "avaliacao");
    await usuario.type(screen.getByLabelText("Texto"), "  Bom kiai, ajustar o ashi.  ");
    await usuario.click(enviar);
    const dialogo = screen.getByRole("dialog");
    expect(
      within(dialogo).getByText(
        "Enviar o parecer (Avaliação)? Depois de enviado, ele não pode ser alterado nem apagado.",
      ),
    ).toBeInTheDocument();
    expect(within(dialogo).getByText("Bom kiai, ajustar o ashi.")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Enviar o parecer" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Enviar o parecer" }));
    expect(await screen.findByText("Parecer enviado.")).toBeInTheDocument();
    expect(screen.getByLabelText("Texto")).toHaveValue("");
    expect(chamadas.filter((c) => c.metodo === "POST").at(-1)?.corpo).toEqual({
      tipo: "avaliacao",
      texto: "Bom kiai, ajustar o ashi.",
    });

    await usuario.type(screen.getByLabelText("Texto"), "x");
    expect(screen.queryByText("Parecer enviado.")).toBeNull();
  });

  it("o kendoca lê os próprios e pagina; o gestor lê sem escrever", async () => {
    const usuario = userEvent.setup();
    const primeira = Array.from({ length: 50 }, (_, i) => parecer(`p${String(i)}`));
    const { chamadas } = await montarSistema(
      {
        ...base("kendoca", "gestor"),
        ...RECEBIDOS,
        [`GET /api/v1/dojos/${A}/pareceres`]: ({ consulta }: Chamada) =>
          consulta?.includes("kendoca_id=") === true
            ? { status: 200, corpo: [] }
            : consulta?.includes("antes=") === true
              ? { status: 200, corpo: [parecer("antigo")] }
              : { status: 200, corpo: primeira },
      },
      { historico: [`/dojo/${A}/pareceres`] },
    );
    expect(await screen.findByRole("heading", { name: "Seus pareceres" })).toBeInTheDocument();
    expect(await screen.findByText("Texto p0")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("Texto antigo")).toBeInTheDocument();
    expect(chamadas.some((c) => c.consulta?.includes("antes=") === true)).toBe(true);

    await usuario.selectOptions(screen.getByLabelText("Aluno"), ALUNO);
    expect(await screen.findByText("Nenhum parecer.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar o parecer" })).toBeNull();
  });

  it("falha ao carregar os pareceres", async () => {
    const usuario = userEvent.setup();
    await montarSistema(
      {
        ...base("kendoca"),
        [`GET /api/v1/dojos/${A}/pareceres`]: [problema(500, "erro-interno"), { status: 200, corpo: [] }],
      },
      { historico: [`/dojo/${A}/pareceres`] },
    );
    await usuario.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhum parecer.")).toBeInTheDocument();
  });
});
