/**
 * E2E da F07-04b (#141): um administrador demo cria o dojo com ele mesmo de gestor e aceita o convite pelo link do
 * e-mail; renomeia o dojo e convida um kendoca; o kendoca abre o link sem sessão (o token não vai para o endereço),
 * faz o primeiro acesso, aceita e concede o consentimento de serviço; o gestor troca o papel dele, encerra o vínculo
 * e vê a auditoria. Cria duas contas demo e torna uma delas administradora no banco local.
 *
 * F07-07d (#154): o dojo é criado pela tela de administração, e o administrador suspende e reativa a conta do
 * kendoca na página de membros antes de trocar o papel.
 *
 * F07-08b (#162; HH6): durante a suspensão, a sessão aberta do kendoca cai e o acesso dele é recusado.
 *
 * #281 (etapa 2b): antes de o kendoca entrar no dojo, o administrador o acha na lista de contas, suspende e reativa, e
 * abre a lista do dojo. Fica aqui para não criar contas: a suíte já usa os 10 cadastros ou recuperações por IP que a API
 * aceita a cada 15 minutos.
 *
 * #173 (ADR 0014): o gestor atribui o 3º Dan ao kendoca, que vê a graduação no perfil, só para leitura.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { criarConta, novaConta, primeiroAcesso, SISTEMA, sufixo } from "./demo";
import { emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";

const gestor = novaConta("adm", "Demo F07 Gestor");
const aluno = novaConta("aluno", "Demo F07 Aluno");
const nomeDojo = `Dojo Demo F07 ${sufixo}`;
let dojoId = "";
let paginaGestor: Page;
let paginaAluno: Page;

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  await criarConta(gestor);
  await criarConta(aluno);
  await tornarAdministrador(gestor.email);
  paginaGestor = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
  paginaAluno = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
});

test("o administrador cria o dojo e aceita o convite de gestor pelo link", async () => {
  await paginaGestor.goto("/entrar");
  await primeiroAcesso(paginaGestor, gestor);
  await expect(paginaGestor.getByRole("heading", { name: `Olá, ${gestor.nome}` })).toBeVisible();
  await expect(paginaGestor.getByRole("button", { name: "Análise" })).toHaveCount(0);

  // Criar dojo pela tela de administração (F07-07d), com o próprio administrador de primeiro gestor.
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await paginaGestor.getByRole("button", { name: "Administração" }).click();
  await paginaGestor.getByRole("link", { name: "Lista de dojos" }).click();
  await paginaGestor.getByLabel("Nome do dojo").fill(nomeDojo);
  await paginaGestor.getByLabel("E-mail do primeiro gestor").fill(gestor.email);
  await paginaGestor.getByRole("button", { name: "Criar dojo" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Criar dojo" }).click();
  await expect(paginaGestor.getByText(`Dojo ${nomeDojo} criado; convite enviado a ${gestor.email}.`)).toBeVisible();
  // Na lista: ainda sem gestor, com o convite pendente.
  const linha = paginaGestor.getByRole("row").filter({ hasText: nomeDojo });
  await expect(linha.getByRole("cell")).toHaveText([/\d/, "0", "0", "0", "1"]);
  dojoId = ((await linha.getByRole("link", { name: nomeDojo }).getAttribute("href")) ?? "").split("/").at(-1) ?? "";
  expect(dojoId).not.toBe("");

  const token = await tokenDoEmail(pasta, gestor.email, antes, "/convite");
  await paginaGestor.goto(`/convite?token=${token}`);
  await expect(paginaGestor).toHaveURL("/convite/aceitar");
  await paginaGestor.getByRole("button", { name: "Aceitar o convite" }).click();
  await expect(paginaGestor).toHaveURL(`/dojo/${dojoId}`);
  await expect(paginaGestor.getByRole("heading", { name: nomeDojo })).toBeVisible();
  await expect(paginaGestor.getByRole("link", { name: "Auditoria" })).toBeVisible();
});

test("o gestor renomeia o dojo e convida um kendoca", async () => {
  await paginaGestor.getByLabel("Nome", { exact: true }).fill(`${nomeDojo} renomeado`);
  await paginaGestor.getByRole("button", { name: "Salvar" }).click();
  await expect(paginaGestor.getByRole("heading", { name: `${nomeDojo} renomeado` })).toBeVisible();

  await paginaGestor.getByRole("link", { name: "Convites" }).click();
  await paginaGestor.getByLabel("E-mail").fill(aluno.email);
  await paginaGestor.getByLabel("Perfil", { exact: true }).selectOption("kendoca");
  await paginaGestor.getByRole("button", { name: "Enviar o convite" }).click();
  await expect(paginaGestor.getByText(`Convite enviado para ${aluno.email}.`)).toBeVisible();
  await expect(paginaGestor.getByText(aluno.email, { exact: true })).toBeVisible();
});

test("o administrador acha a conta sem dojo na lista, suspende e reativa, e vê a lista do dojo", async () => {
  await paginaGestor.getByRole("link", { name: "Contas", exact: true }).click();
  await expect(paginaGestor).toHaveURL("/admin/contas");
  const busca = paginaGestor.getByRole("search");
  await busca.getByLabel("Nome ou e-mail").fill(aluno.email);
  await busca.getByLabel("Dojo").selectOption({ label: "Sem dojo" });
  await busca.getByRole("button", { name: "Buscar" }).click();
  await expect(paginaGestor.getByText("Contas na lista: 1", { exact: true })).toBeVisible();
  // O e-mail buscado não vai para o endereço (CV4).
  await expect(paginaGestor).toHaveURL("/admin/contas");

  const linha = paginaGestor.getByRole("row", { name: aluno.nome });
  for (const [acao, oposta] of [
    ["Suspender a conta", "Reativar a conta"],
    ["Reativar a conta", "Suspender a conta"],
  ] as const) {
    await linha.getByRole("button", { name: acao }).click();
    await paginaGestor.getByRole("dialog").getByRole("button", { name: acao }).click();
    await expect(linha.getByRole("button", { name: oposta })).toBeVisible();
  }

  await paginaGestor.goto(`/dojo/${dojoId}/contas`);
  const tabela = paginaGestor.getByRole("table", { name: "Contas" });
  await expect(tabela.getByRole("row", { name: gestor.nome })).toContainText(gestor.email);
  await expect(tabela.getByRole("row", { name: aluno.nome })).toHaveCount(0);
});

test("o kendoca aceita pelo link sem sessão e concede o consentimento de serviço", async () => {
  const pasta = pastaDosEmails();
  const token = await tokenDoEmail(pasta, aluno.email, new Set(), "/convite");
  await paginaAluno.goto(`/convite?token=${token}`);
  await expect(paginaAluno).toHaveURL("/entrar?volta=%2Fconvite%2Faceitar");
  expect(paginaAluno.url()).not.toContain(token);
  await primeiroAcesso(paginaAluno, aluno);
  await expect(paginaAluno).toHaveURL("/convite/aceitar");
  await paginaAluno.getByRole("button", { name: "Aceitar o convite" }).click();

  await expect(paginaAluno).toHaveURL("/conta/consentimentos");
  const painel = paginaAluno.getByRole("region", { name: `${nomeDojo} renomeado` });
  await expect(paginaAluno.getByText("Os termos são rascunho, sem validação jurídica.")).toBeVisible();
  await painel.getByRole("button", { name: "Conceder" }).first().click();
  await expect(painel.getByText(/Concedido em/)).toBeVisible();
});

test("o gestor atribui a graduação, e o kendoca a vê no perfil", async () => {
  await paginaGestor.goto(`/dojo/${dojoId}/membros`);
  const item = paginaGestor.getByRole("listitem").filter({ hasText: aluno.nome });
  await item.getByLabel(`Graduação de ${aluno.nome}`).selectOption("dan3");
  await item.getByRole("button", { name: "Salvar a graduação" }).click();
  await expect(item.getByText(`Graduação de ${aluno.nome} salva.`)).toBeVisible();
  await expect(item.getByText(`${aluno.nome} (3º Dan)`)).toBeVisible();
  await paginaAluno.goto("/conta");
  await expect(paginaAluno.getByText("3º Dan")).toBeVisible();
});

test("o gestor troca o papel do kendoca, encerra o vínculo e vê a auditoria", async () => {
  await paginaGestor.goto(`/dojo/${dojoId}/membros`);
  const item = paginaGestor.getByRole("listitem").filter({ hasText: aluno.nome });

  // O administrador suspende e reativa a conta (F07-07d, GG5).
  await item.getByLabel(`Motivo da suspensão de ${aluno.nome}`).selectOption("seguranca");
  await item.getByRole("button", { name: "Suspender a conta" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Suspender a conta" }).click();
  await expect(item.getByText("Conta: suspensa pela administração")).toBeVisible();
  await paginaAluno.goto("/conta");
  await expect(paginaAluno).toHaveURL("/entrar?volta=%2Fconta");
  await paginaAluno.getByLabel("E-mail").fill(aluno.email);
  await paginaAluno.getByLabel("Senha").fill(aluno.senha);
  await paginaAluno.getByRole("button", { name: "Entrar" }).click();
  await expect(paginaAluno.getByRole("alert")).toHaveText("Esta conta está suspensa.");
  await item.getByRole("button", { name: "Reativar a conta" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Reativar a conta" }).click();
  await expect(item.getByRole("button", { name: "Suspender a conta" })).toBeVisible();
  await expect(item.getByText("Conta: suspensa pela administração")).toHaveCount(0);

  await item.getByLabel(`Novo perfil de ${aluno.nome}`).selectOption("professor");
  await item.getByRole("button", { name: "Trocar o perfil" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Trocar o perfil" }).click();
  await expect(item.getByText(/^Sensei desde/)).toBeVisible();

  await item.getByRole("button", { name: "Encerrar o vínculo" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Encerrar o vínculo" }).click();
  await expect(paginaGestor.getByRole("listitem").filter({ hasText: aluno.nome })).toHaveCount(0);

  await paginaGestor.getByRole("link", { name: "Auditoria" }).click();
  // A da plataforma (#281, etapa 3b), filtrada pelo dojo. As opções do filtro têm os mesmos textos: vale a tabela.
  await expect(paginaGestor).toHaveURL("/admin/auditoria");
  await paginaGestor.goto(`/dojo/${dojoId}/auditoria`);
  await expect(paginaGestor).toHaveURL(`/admin/auditoria?dojo=${dojoId}`);
  const registros = paginaGestor.getByRole("table", { name: "Auditoria" }).getByRole("row");
  await expect(registros.filter({ hasText: "Papel trocado" }).first()).toBeVisible();
  await expect(registros.filter({ hasText: "Graduação atribuída" }).first()).toBeVisible();
  await expect(registros.filter({ hasText: "Vínculo encerrado" }).first()).toBeVisible();
  await expect(registros.filter({ hasText: "Convite aceito" }).first()).toBeVisible();
});
