export function pastaDosEmails(): string;
export function emailsAtuais(pasta: string): Promise<Set<string>>;
export function tokenDoEmail(pasta: string, para: string, antes: Set<string>, caminho: string): Promise<string>;
