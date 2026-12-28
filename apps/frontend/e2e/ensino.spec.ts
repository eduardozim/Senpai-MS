/**
 * E2E da F07-04c (#141): o administrador demo cria o dojo como gestor, convida a si mesmo como professor e convida
 * um kendoca; o gestor cria uma atividade; o kendoca entra, concede o consentimento de serviço e compartilha com o
 * professor; o professor cria uma meta, conclui e envia um parecer depois de revisar a prévia; o kendoca vê tudo.
 * Cria duas contas demo e torna uma delas administradora no banco local.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { criarConta, criarDojoComoGestor, novaConta, primeiroAcesso, SISTEMA, sufixo } from "./demo";
import { emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";

const professor = novaConta("prof", "Demo F07 Professor");
const aluno = novaConta("kendoca", "Demo F07 Kendoca");
const nomeDojo = `Dojo Demo F07 Ensino ${sufixo}`;
const atividade = `Treino de kirikaeshi ${sufixo}`;
const meta = `Melhorar o men ${sufixo}`;
const parecer = `Bom kiai; ajustar o ashi. ${sufixo}`;
let dojoId = "";
let paginaProfessor: Page;
let paginaAluno: Page;

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

async function convidar(page: Page, email: string, papel: string) {
  await page.goto(`/dojo/${dojoId}/convites`);
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Perfil", { exact: true }).selectOption(papel);
  await page.getByRole("button", { name: "Enviar o convite" }).click();
  await expect(page.getByText(`Convite enviado para ${email}.`)).toBeVisible();
}

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  await criarConta(professor);
  await criarConta(aluno);
  await tornarAdministrador(professor.email);
  paginaProfessor = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
  paginaAluno = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
});

test("o gestor também é professor, convida o kendoca e cria uma atividade", async () => {
  await paginaProfessor.goto("/entrar");
  await primeiroAcesso(paginaProfessor, professor);
  await expect(paginaProfessor.getByRole("heading", { name: `Olá, ${professor.nome}` })).toBeVisible();
  dojoId = await criarDojoComoGestor(paginaProfessor, nomeDojo, professor.email);

  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await convidar(paginaProfessor, professor.email, "professor");
  const token = await tokenDoEmail(pasta, professor.email, antes, "/convite");
  await paginaProfessor.goto(`/convite?token=${token}`);
  await paginaProfessor.getByRole("button", { name: "Aceitar o convite" }).click();
  await expect(paginaProfessor).toHaveURL(`/dojo/${dojoId}`);
  await convidar(paginaProfessor, aluno.email, "kendoca");

  await paginaProfessor.getByRole("button", { name: "Desempenho do Dojo" }).click();
  await paginaProfessor.getByRole("link", { name: "Atividades" }).click();
  await paginaProfessor.getByLabel("Título").fill(atividade);
  await paginaProfessor.getByLabel("Descrição (opcional)").fill("Levar bogu completo.");
  await paginaProfessor.getByRole("button", { name: "Criar a atividade" }).click();
  await expect(paginaProfessor.getByText(atividade, { exact: true })).toBeVisible();
});

test("o kendoca entra, consente, compartilha com o professor e vê a atividade", async () => {
  const token = await tokenDoEmail(pastaDosEmails(), aluno.email, new Set(), "/convite");
  await paginaAluno.goto(`/convite?token=${token}`);
  await primeiroAcesso(paginaAluno, aluno);
  await paginaAluno.getByRole("button", { name: "Aceitar o convite" }).click();
  await expect(paginaAluno).toHaveURL("/conta/consentimentos");
  const painel = paginaAluno.getByRole("region", { name: nomeDojo });
  await painel.getByRole("button", { name: "Conceder" }).first().click();
  await expect(painel.getByText(/Concedido em/)).toBeVisible();

  await paginaAluno.goto("/conta/compartilhamentos");
  await paginaAluno.getByLabel("E-mail do sensei ou gestor").fill(professor.email);
  await paginaAluno.getByRole("button", { name: "Compartilhar" }).click();
  await expect(paginaAluno.getByText(/^Análises, sem os vídeos, desde/)).toBeVisible();

  await paginaAluno.goto(`/dojo/${dojoId}/atividades`);
  await expect(paginaAluno.getByText(atividade, { exact: true })).toBeVisible();
  await expect(paginaAluno.getByRole("button", { name: "Criar a atividade" })).toHaveCount(0);
});

test("o professor cria e conclui uma meta e envia um parecer depois da prévia", async () => {
  await paginaProfessor.goto(`/dojo/${dojoId}/metas`);
  await paginaProfessor.getByLabel("Aluno").selectOption({ label: aluno.nome });
  await paginaProfessor.getByLabel("Título").fill(meta);
  await paginaProfessor.getByLabel("Prazo (opcional)").fill("2027-03-01");
  await paginaProfessor.getByRole("button", { name: "Criar a meta" }).click();
  const item = paginaProfessor.getByRole("listitem").filter({ hasText: meta });
  await expect(item.getByText(/^Aberta\./)).toBeVisible();
  await item.getByRole("button", { name: "Concluir" }).click();
  await paginaProfessor.getByRole("dialog").getByRole("button", { name: "Concluir" }).click();
  await expect(item.getByText(/^Concluída\./)).toBeVisible();

  await paginaProfessor.getByRole("link", { name: "Pareceres" }).click();
  // A página de metas também tem o campo Aluno: espera a página de pareceres antes de escolher.
  await expect(paginaProfessor.getByRole("heading", { name: "Pareceres dos alunos" })).toBeVisible();
  await paginaProfessor.getByLabel("Aluno").selectOption({ label: aluno.nome });
  await paginaProfessor.getByLabel("Tipo").selectOption("avaliacao");
  await paginaProfessor.getByLabel("Texto").fill(parecer);
  await paginaProfessor.getByRole("button", { name: "Enviar o parecer" }).click();
  const dialogo = paginaProfessor.getByRole("dialog");
  await expect(dialogo.getByText(parecer)).toBeVisible();
  await dialogo.getByRole("button", { name: "Enviar o parecer" }).click();
  await expect(paginaProfessor.getByText("Parecer enviado.")).toBeVisible();
  await expect(paginaProfessor.getByRole("listitem").filter({ hasText: parecer })).toBeVisible();
});

test("o kendoca vê a meta concluída e o parecer", async () => {
  await paginaAluno.goto(`/dojo/${dojoId}/metas`);
  const item = paginaAluno.getByRole("listitem").filter({ hasText: meta });
  await expect(item.getByText(/^Concluída\. Por Demo F07 Professor/)).toBeVisible();
  await expect(paginaAluno.getByRole("button", { name: "Concluir" })).toHaveCount(0);

  await paginaAluno.goto(`/dojo/${dojoId}/pareceres`);
  const recebido = paginaAluno.getByRole("listitem").filter({ hasText: parecer });
  await expect(recebido.getByText(/^Avaliação de Demo F07 Professor/)).toBeVisible();
  await expect(paginaAluno.getByRole("button", { name: "Enviar o parecer" })).toHaveCount(0);
});
