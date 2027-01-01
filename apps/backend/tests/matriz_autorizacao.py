"""Matriz de autorização da API, por operação e persona (F06-08b, #126; decisões U4, V8 e V9).

A tabela `MATRIZ` diz, para cada operação do OpenAPI e cada uma das nove personas, o resultado esperado:
`permitido` (nem 401, nem 403, nem 404, nem 5xx) ou o código exato da recusa. `test_autorizacao.py` chama a API e
confere; o documento `docs/F06-matriz-autorizacao.md` é gerado daqui (rode `python tests/matriz_autorizacao.py` em
`apps/backend`) e conferido pelo teste. Mudar uma linha muda a regra de acesso: exige aprovação.
"""

from __future__ import annotations

import sys
from pathlib import Path

PERMITIDO = "permitido"
SIM = PERMITIDO
ANONIMO = "nao-autenticado"  # 401
NEGADO = "sem-permissao"  # 403
OCULTO = "nao-encontrado"  # 404: o recurso não aparece para quem não tem acesso

PERSONAS = (
    "anonimo",
    "sem_vinculo",
    "kendoca",
    "outro_kendoca",
    "professor",
    "gestor",
    "gestor_outro_dojo",
    "admin",
    "responsavel",
)
TITULOS = {
    "anonimo": "Anônimo",
    "sem_vinculo": "Sem vínculo",
    "kendoca": "Kendoca",
    "outro_kendoca": "Outro kendoca",
    "professor": "Professor",
    "gestor": "Gestor",
    "gestor_outro_dojo": "Gestor de B",
    "admin": "Admin",
    "responsavel": "Responsável",
}
DESCRICOES = {
    "anonimo": "sem sessão",
    "sem_vinculo": "conta completa, sem vínculo com dojo",
    "kendoca": "kendoca do dojo A, titular dos recursos usados",
    "outro_kendoca": "outro kendoca do dojo A",
    "professor": "professor do dojo A, com quem o kendoca compartilhou as análises e os vídeos",
    "gestor": "gestor do dojo A, sem compartilhamento",
    "gestor_outro_dojo": "gestor do dojo B",
    "admin": "administrador da plataforma, sem vínculo com o dojo A",
    "responsavel": "responsável por um menor que é kendoca do dojo A; titular das rotas `/responsaveis/menores/{menor_id}`",
}


def _linha(padrao: str, **excecoes: str) -> dict[str, str]:
    assert set(excecoes) <= set(PERSONAS), excecoes
    return {persona: excecoes.get(persona, padrao) for persona in PERSONAS}


MATRIZ: dict[str, dict[str, str]] = {
    "GET /api/v1/health": _linha(SIM),
    "GET /api/v1/ready": _linha(SIM),
    "POST /api/v1/auth/cadastro": _linha(SIM),
    "POST /api/v1/auth/email/confirmar": _linha(SIM),
    "POST /api/v1/auth/login": _linha(SIM),
    "POST /api/v1/auth/mfa/configurar": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/auth/mfa/ativar": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/auth/mfa/verificar": _linha("codigo-mfa-invalido", anonimo=ANONIMO),
    "POST /api/v1/auth/mfa/celular/desafio": _linha("celular-nao-encontrado", anonimo=ANONIMO),
    "POST /api/v1/auth/mfa/celular/verificar": _linha("desafio-vencido", anonimo=ANONIMO),
    "POST /api/v1/auth/recuperacao": _linha(SIM),
    "POST /api/v1/auth/recuperacao/concluir": _linha(SIM),
    "POST /api/v1/auth/exclusao/cancelar": _linha(SIM),
    "POST /api/v1/auth/logout": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/auth/sessoes": _linha(SIM, anonimo=ANONIMO),
    "DELETE /api/v1/auth/sessoes/{sessao_id}": _linha("sessao-nao-encontrada", anonimo=ANONIMO, kendoca=SIM),
    "GET /api/v1/me": _linha(SIM, anonimo=ANONIMO),
    "PATCH /api/v1/me": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/dojos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/dojos/{dojo_id}": _linha(
        SIM, anonimo=ANONIMO, sem_vinculo=OCULTO, gestor_outro_dojo=OCULTO, responsavel=OCULTO
    ),
    "PATCH /api/v1/dojos/{dojo_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "POST /api/v1/dojos/{dojo_id}/convites": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=SIM, admin=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/convites": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/perfis": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "DELETE /api/v1/dojos/{dojo_id}/convites/{convite_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/membros": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=SIM, admin=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/contas": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "PUT /api/v1/dojos/{dojo_id}/membros/{usuario_id}/graduacao": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "PATCH /api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "DELETE /api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=NEGADO, gestor=SIM, admin=SIM
    ),
    "POST /api/v1/convites/aceitar": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/dojos/{dojo_id}/sessoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/sessoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "PATCH /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/videos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/poses": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/transmissoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/cancelar": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    # Fonte RTSP pelo gateway (F08-08b, #233; ADR 0016): as regras da própria transmissão.
    "PUT /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "DELETE /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp/token": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    # Celular na conta (F08-08f, #256): cada pessoa só vê e muda as próprias câmeras.
    "POST /api/v1/me/celulares": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/me/celulares": _linha(SIM, anonimo=ANONIMO),
    "DELETE /api/v1/me/celulares/{celular_id}": _linha("celular-nao-encontrado", anonimo=ANONIMO, kendoca=SIM),
    "GET /api/v1/me/cameras": _linha(SIM, anonimo=ANONIMO),
    "PUT /api/v1/me/cameras/{camera_id}": _linha(SIM, anonimo=ANONIMO),
    "DELETE /api/v1/me/cameras/{camera_id}": _linha(SIM, anonimo=ANONIMO),
    "PATCH /api/v1/dojos/{dojo_id}/videos/{video_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/videos/{video_id}/concluir": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/videos/{video_id}/url": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/poses/{pose_id}/url": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "DELETE /api/v1/dojos/{dojo_id}/videos/{video_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "PUT /api/v1/objetos/{token}": _linha(SIM),
    "GET /api/v1/objetos/{token}": _linha(SIM),
    "POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analises": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}/cancelar": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/analises/{analise_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/analises/{analise_id}/eventos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/analises/{analise_id}/correcoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    # F08-05a (#219): com um ângulo só, o titular recebe 409 `angulos-insuficientes`, que conta como permitido.
    "POST /api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/analise-fundida": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/historico": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "POST /api/v1/dojos/{dojo_id}/compartilhamentos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/compartilhamentos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/compartilhamentos/recebidos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=SIM
    ),
    "DELETE /api/v1/dojos/{dojo_id}/compartilhamentos/{compartilhamento_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=NEGADO, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/eventos/{evento_id}/revisoes": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/revisoes/recebidas": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "POST /api/v1/dojos/{dojo_id}/atividades": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=SIM
    ),
    "GET /api/v1/dojos/{dojo_id}/atividades": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "DELETE /api/v1/dojos/{dojo_id}/atividades/{atividade_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=SIM
    ),
    "POST /api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/metas": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/metas": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "PATCH /api/v1/dojos/{dojo_id}/metas/{meta_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "POST /api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/pareceres": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=NEGADO, outro_kendoca=NEGADO, professor=SIM, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/pareceres": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=SIM, gestor=SIM
    ),
    "GET /api/v1/termos": _linha(SIM),
    "POST /api/v1/dojos/{dojo_id}/consentimentos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=NEGADO, gestor=NEGADO
    ),
    "GET /api/v1/dojos/{dojo_id}/consentimentos": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, outro_kendoca=SIM, professor=NEGADO, gestor=NEGADO
    ),
    "DELETE /api/v1/dojos/{dojo_id}/consentimentos/{consentimento_id}": _linha(
        OCULTO, anonimo=ANONIMO, kendoca=SIM, professor=NEGADO, gestor=NEGADO
    ),
    # Preparação física do app SenpAI Mobile (A2, Senpai_Mobile_Android#2): só os próprios dados, fora de dojo.
    "GET /api/v1/me/consentimentos": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/me/consentimentos": _linha(SIM, anonimo=ANONIMO),
    "DELETE /api/v1/me/consentimentos/{consentimento_id}": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "GET /api/v1/me/preparacao/backup/versao": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/me/preparacao/backup": _linha(SIM, anonimo=ANONIMO),
    "PUT /api/v1/me/preparacao/backup": _linha(SIM, anonimo=ANONIMO),
    # IA da preparação física (A3 + A4, Senpai_Mobile_Android#3): fotos e tarefas só da própria pessoa.
    "POST /api/v1/me/preparacao/fotos": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/me/preparacao/fotos/{foto_id}/concluir": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "POST /api/v1/me/preparacao/ia/fichas": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/me/preparacao/ia/leituras": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "GET /api/v1/me/tarefas/{tarefa_id}": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "POST /api/v1/me/tarefas/{tarefa_id}/cancelar": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "POST /api/v1/responsaveis/confirmar": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/responsaveis/menores": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/responsaveis/menores/{menor_id}": _linha(OCULTO, anonimo=ANONIMO, responsavel=SIM),
    "POST /api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos": _linha(
        OCULTO, anonimo=ANONIMO, responsavel=SIM
    ),
    "DELETE /api/v1/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}": _linha(
        OCULTO, anonimo=ANONIMO, responsavel=SIM
    ),
    "POST /api/v1/me/exportacao": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/me/exportacoes": _linha(SIM, anonimo=ANONIMO),
    "GET /api/v1/me/exportacoes/{exportacao_id}/url": _linha(OCULTO, anonimo=ANONIMO, kendoca=SIM),
    "POST /api/v1/me/exclusao": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/me/mfa/reiniciar": _linha(SIM, anonimo=ANONIMO),
    "POST /api/v1/responsaveis/menores/{menor_id}/exportacao": _linha(OCULTO, anonimo=ANONIMO, responsavel=SIM),
    "GET /api/v1/responsaveis/menores/{menor_id}/exportacoes": _linha(OCULTO, anonimo=ANONIMO, responsavel=SIM),
    "GET /api/v1/responsaveis/menores/{menor_id}/exportacoes/{exportacao_id}/url": _linha(
        OCULTO, anonimo=ANONIMO, responsavel=SIM
    ),
    "POST /api/v1/responsaveis/menores/{menor_id}/exclusao": _linha(OCULTO, anonimo=ANONIMO, responsavel=SIM),
    "GET /api/v1/admin/dojos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/contas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/auditoria": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/perfis": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/configuracoes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/configuracoes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/perfis": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PATCH /api/v1/admin/perfis/{perfil_id}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "DELETE /api/v1/admin/perfis/{perfil_id}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/perfis/{perfil_id}/permissoes/{permissao}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/usuarios/{usuario_id}/suspender": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/usuarios/{usuario_id}/reativar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/fontes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/fontes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/fontes/{fonte_id}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "DELETE /api/v1/admin/laboratorio/fontes/{fonte_id}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/fontes/{fonte_id}/licencas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/fontes/{fonte_id}/licencas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/licencas/{licenca_id}/aplicar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/licencas/{licenca_id}/retirar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/videos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/videos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/videos/{video_id}/retirar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/videos/{video_id}/liberar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/manifesto": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/videos/procurar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/videos/{video_id}/nao-serve": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "DELETE /api/v1/admin/laboratorio/videos/{video_id}/nao-serve": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/videos/{video_id}/extracao": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/extracoes/{extracao_id}/pedacos/{numero}": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/concluir": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/arquivo-ilegivel": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/cancelar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/acompanhamentos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/extracoes/{extracao_id}/quadros": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/extracoes/{extracao_id}/lados": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/extracoes/{extracao_id}/lutadores": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/acompanhar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/refazer": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/sugestoes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/extracoes/{extracao_id}/sugestoes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/fila": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/respostas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/respostas/{resposta_id}/corrigir": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/marcas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/corrigir": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/apagar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/marcas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/extracoes/{extracao_id}/assistido": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/canais": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/canais": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/canais/{canal_id}/autorizar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/canais/{canal_id}/rejeitar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/buscas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/buscas": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/buscas/{busca_id}/cancelar": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/ajustes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/ajustes": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/coletor": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/admin/laboratorio/coletor/chave": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "DELETE /api/v1/admin/laboratorio/coletor/chave": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/conta": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "PUT /api/v1/admin/laboratorio/conta": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "DELETE /api/v1/admin/laboratorio/conta": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "GET /api/v1/admin/laboratorio/regulamentos": _linha(NEGADO, anonimo=ANONIMO, admin=SIM),
    "POST /api/v1/coletor/buscas/proxima": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/achados": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/canais/{canal_id}/identificar": _linha("chave-invalida"),
    "GET /api/v1/coletor/buscas/{busca_id}/downloads": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/downloads": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/falhas": _linha("chave-invalida"),
    "GET /api/v1/coletor/buscas/{busca_id}/conta": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/conta/resultado": _linha("chave-invalida"),
    "POST /api/v1/coletor/buscas/{busca_id}/encerrar": _linha("chave-invalida"),
    "PUT /api/v1/coletor/regulamentos/{codigo}": _linha("chave-invalida"),
}

NOTAS = {
    "POST /api/v1/auth/cadastro": "Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.",
    "POST /api/v1/auth/mfa/configurar": "Só com a sessão à espera do MFA; o teste abre uma, com login, para cada persona.",
    "POST /api/v1/auth/mfa/verificar": "Com um código errado: `codigo-mfa-invalido` (401) para quem tem a sessão à espera do MFA.",
    "DELETE /api/v1/auth/sessoes/{sessao_id}": "Uma sessão a mais do kendoca, criada para cada chamada: a de outra pessoa responde `sessao-nao-encontrada` (404).",
    "POST /api/v1/auth/logout": "Numa sessão a mais da própria persona, criada para a chamada.",
    "POST /api/v1/convites/aceitar": "Com um token fictício: a recusa vem do token, não da autorização.",
    "PUT /api/v1/objetos/{token}": "A URL temporária é a credencial (F06-05): quem a tem envia ou baixa, com ou sem sessão.",
    "GET /api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}": "A tarefa é de quem pediu a análise: o professor com compartilhamento vê a análise e os eventos, não a tarefa.",
    "GET /api/v1/dojos/{dojo_id}/sessoes": "As listas do dojo respondem a todo membro, filtradas pelo que cada um pode ver; o filtro é conferido nos testes de cada etapa, não aqui.",
    "POST /api/v1/responsaveis/confirmar": "Com um token fictício: a recusa vem do token, não da autorização.",
    "POST /api/v1/me/exclusao": "Por último, com a senha e um código de recuperação: a conta de cada persona entra em exclusão pendente.",
    "DELETE /api/v1/me/consentimentos/{consentimento_id}": "O consentimento pessoal do kendoca: para as outras personas ele não existe.",
    "POST /api/v1/me/mfa/reiniciar": "Numa sessão a mais da persona, com a senha e um código de recuperação; depois, o teste devolve o MFA e as sessões dela.",
    "POST /api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar": "Uma conta avulsa com MFA ativo, nova a cada chamada.",
    "GET /api/v1/me/preparacao/backup": "Cada persona grava antes o próprio backup; quem ainda não tem recebe 404, que não é recusa.",
    "POST /api/v1/me/preparacao/fotos": "Cada persona concede antes o consentimento `preparacao-ia`; a foto é dela.",
    "POST /api/v1/me/preparacao/ia/fichas": "Com o provedor `falso` e o consentimento `preparacao-ia` de cada persona; o pedido é dela.",
    "POST /api/v1/me/preparacao/ia/leituras": "Com uma foto enviada do kendoca, nova a cada chamada: para as outras personas ela não existe.",
    "PUT /api/v1/me/cameras/{camera_id}": "Só pelo app (`so-no-app`, 403, fora dele); o teste manda o cabeçalho do cliente. A câmera é da própria persona, mesmo com o id igual ao de outra conta.",
    "POST /api/v1/me/celulares": "Só pelo app (`so-no-app`, 403, fora dele). O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha.",
    "DELETE /api/v1/me/celulares/{celular_id}": "Um celular novo do kendoca a cada chamada: para as outras personas ele não existe (404).",
    "POST /api/v1/auth/mfa/celular/desafio": "Só pelo app, com a sessão à espera do MFA. O celular não existe: `celular-nao-encontrado` (404).",
    "POST /api/v1/auth/mfa/celular/verificar": "Só pelo app, com a sessão à espera do MFA, sem ter pedido o desafio: `desafio-vencido` (401).",
    "GET /api/v1/me/tarefas/{tarefa_id}": "Uma tarefa de IA do kendoca: para as outras personas ela não existe.",
}
for _acao in ("licencas/{licenca_id}/aplicar", "licencas/{licenca_id}/retirar", "videos/{video_id}/retirar"):
    NOTAS[f"POST /api/v1/admin/laboratorio/{_acao}"] = "Um registro do laboratório, novo a cada chamada."
NOTAS["DELETE /api/v1/admin/laboratorio/fontes/{fonte_id}"] = "Uma fonte sem vídeos, nova a cada chamada."
NOTAS["POST /api/v1/admin/laboratorio/videos/{video_id}/liberar"] = (
    "Um vídeo novo, sem bloqueio do legado: o administrador recebe `video-sem-bloqueio` (409), que não é recusa de acesso."
)
for _acao in ("concluir", "arquivo-ilegivel", "cancelar"):
    NOTAS[f"POST /api/v1/admin/laboratorio/extracoes/{{extracao_id}}/{_acao}"] = "Uma extração aberta, nova a cada chamada."
NOTAS["PUT /api/v1/admin/laboratorio/extracoes/{extracao_id}/pedacos/{numero}"] = (
    "Uma extração nova a cada chamada, com um quadro sintético."
)
for _acao in ("GET quadros", "PUT lutadores", "POST acompanhar", "POST refazer", "POST sugestoes"):
    _verbo, _rota = _acao.split()
    NOTAS[f"{_verbo} /api/v1/admin/laboratorio/extracoes/{{extracao_id}}/{_rota}"] = (
        "Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é "
        "recusa de acesso."
    )
NOTAS["POST /api/v1/admin/laboratorio/curadoria/fila"] = "Só lê, com a lista de vídeos vazia; é POST porque a lista pode ser longa."
NOTAS["POST /api/v1/admin/laboratorio/curadoria/marcas"] = NOTAS["POST /api/v1/admin/laboratorio/curadoria/fila"]
for _acao in (
    "curadoria/respostas",
    "curadoria/respostas/{resposta_id}/corrigir",
    "curadoria/marcas/{resposta_id}/corrigir",
    "curadoria/marcas/{resposta_id}/apagar",
    "extracoes/{extracao_id}/marcas",
    "extracoes/{extracao_id}/assistido",
):
    NOTAS[f"POST /api/v1/admin/laboratorio/{_acao}"] = (
        "Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que "
        "não é recusa de acesso."
    )
NOTAS["PUT /api/v1/admin/laboratorio/videos/{video_id}/nao-serve"] = "Um vídeo novo a cada chamada."
NOTAS["DELETE /api/v1/admin/laboratorio/videos/{video_id}/nao-serve"] = (
    "Um vídeo novo, sem a marca: o administrador recebe `video-sem-marca` (409), que não é recusa de acesso."
)
NOTAS["POST /api/v1/admin/laboratorio/videos/{video_id}/extracao"] = (
    "Um vídeo novo, sem licença: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso."
)
NOTAS["DELETE /api/v1/admin/laboratorio/coletor/chave"] = "A chave é criada antes de cada chamada."
NOTAS["DELETE /api/v1/admin/laboratorio/conta"] = "A conta de download é gravada antes de cada chamada, com um conteúdo fictício."
NOTAS["PUT /api/v1/admin/laboratorio/conta"] = (
    "Com um arquivo sem cookies: o administrador recebe `cookies-invalidos` (422), que não é recusa de acesso."
)
for _operacao in MATRIZ:
    if "/api/v1/coletor/" in _operacao:
        NOTAS[_operacao] = "Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador."
NOTAS["POST /api/v1/auth/email/confirmar"] = NOTAS["POST /api/v1/auth/login"] = NOTAS["POST /api/v1/auth/cadastro"]
NOTAS["POST /api/v1/auth/recuperacao"] = NOTAS["POST /api/v1/auth/recuperacao/concluir"] = NOTAS[
    "POST /api/v1/auth/cadastro"
]
NOTAS["POST /api/v1/auth/exclusao/cancelar"] = NOTAS["POST /api/v1/auth/cadastro"]
NOTAS["POST /api/v1/auth/mfa/ativar"] = NOTAS["POST /api/v1/auth/mfa/configurar"]
NOTAS["GET /api/v1/objetos/{token}"] = NOTAS["PUT /api/v1/objetos/{token}"]
NOTAS["DELETE /api/v1/me/cameras/{camera_id}"] = NOTAS["PUT /api/v1/me/cameras/{camera_id}"]
NOTAS["GET /api/v1/me/preparacao/backup/versao"] = NOTAS["GET /api/v1/me/preparacao/backup"]
NOTAS["POST /api/v1/me/preparacao/fotos/{foto_id}/concluir"] = NOTAS["POST /api/v1/me/preparacao/ia/leituras"]
NOTAS["POST /api/v1/me/tarefas/{tarefa_id}/cancelar"] = NOTAS["GET /api/v1/me/tarefas/{tarefa_id}"]

DIVERGENCIAS = (
    (
        "**Consentimentos (serviço e treino):** a matriz proposta diz “próprio” para todos os papéis. Na F06-07c1 os "
        "consentimentos ficaram por dojo e só do kendoca, porque só ele envia vídeo: professor e gestor recebem "
        "`sem-permissao`. Decisão registrada em F06-backend-apis.md."
    ),
    (
        "**Responsável:** a matriz proposta diz “menor” para ver sessões, análises, eventos, metas e histórico e para "
        "compartilhar. Hoje o responsável só alcança o perfil, os vínculos, os consentimentos, a exportação e a exclusão "
        "do menor, pelas rotas `/responsaveis/menores/{menor_id}`; nas rotas do dojo recebe `nao-encontrado`. Ver os "
        "dados do menor pelas rotas de sempre ficou para outra etapa (respostas de 2026-12-16)."
    ),
    (
        "**Administrador:** a matriz proposta diz “S” para convidar e gerir vínculos e ver membros (metadados), e “N” para sessões, vídeos e análises; é o que a tabela confere. A lista de todos os dojos "
        "(`GET /admin/dojos`) e a suspensão vieram na F06-08b (V1 a V6). A auditoria é só dele, por `GET /admin/auditoria`: "
        "o gestor perdeu a do dojo na etapa 3b da #281 (AU2)."
    ),
    (
        "**Permissões do perfil:** a tabela vale com todas as permissões ligadas, que é o padrão, e é o teto. Desde a "
        "etapa 4b da #281, o administrador pode desligar algumas do professor e do gestor; quem fica sem a permissão "
        "recebe `sem-permissao`. `test_permissoes.py` confere cada uma. Desde a etapa 4c, também há perfis criados pelo "
        "administrador, sempre com menos que o papel de origem (`test_perfis_criados.py`)."
    ),
)

LIMITES = (
    (
        "O teste confere a barreira de autorização de cada operação, não o conteúdo das respostas permitidas: o filtro "
        "das listas e o isolamento entre dojos têm testes próprios em cada etapa."
    ),
    "As rotas públicas recebem um corpo inválido, para não gastar os limites por IP nem criar contas.",
    (
        "Os recursos são os do kendoca do dojo A e os do menor; uma persona com outros recursos (por exemplo, o outro "
        "kendoca com as próprias sessões) é coberta pelos testes de cada etapa."
    ),
    (
        "Os WebSockets do progresso (`/api/v1/ws`) e da transmissão ao vivo (`/api/v1/ws/transmissoes/{id}`) não "
        "estão no OpenAPI e ficam fora desta tabela; têm testes próprios."
    ),
)


def _celula(valor: str) -> str:
    return {PERMITIDO: "sim", ANONIMO: "401", NEGADO: "403", OCULTO: "404"}.get(valor, f"`{valor}`")


def documento() -> str:
    """O Markdown de `docs/F06-matriz-autorizacao.md`, gerado da tabela."""
    partes = [
        "# Matriz de autorização da API",
        "",
        (
            "> Gerado de `apps/backend/tests/matriz_autorizacao.py` com `python tests/matriz_autorizacao.py`, em "
            "`apps/backend`. Não edite à mão: `test_documento_da_matriz` confere que o documento e a tabela batem, e "
            "`test_autorizacao_em_massa` chama cada operação do OpenAPI com cada persona e confere o resultado (F06-08b, "
            "#126; decisões U4, V8 e V9)."
        ),
        "",
        "Mudar uma linha muda uma regra de acesso: exige aprovação do responsável pelo produto.",
        "",
        "## Personas",
        "",
        *[f"- **{TITULOS[p]}:** {DESCRICOES[p]}." for p in PERSONAS],
        "",
        "## Legenda",
        "",
        (
            "- **sim:** permitido. A resposta não é 401, 403, 404 nem 5xx; um 409, 422 ou 429 conta como permitido, "
            "porque a recusa veio de outra regra."
        ),
        "- **401:** `nao-autenticado`.",
        "- **403:** `sem-permissao`.",
        "- **404:** `nao-encontrado`: o recurso não aparece para quem não tem acesso.",
        "- **Outro código:** o código exato do problema (RFC 9457).",
        "",
        "## Matriz",
        "",
        "| Operação | " + " | ".join(TITULOS[p] for p in PERSONAS) + " |",
        "| --- | " + " | ".join("---" for _ in PERSONAS) + " |",
    ]
    for chave, linha in MATRIZ.items():
        metodo, caminho = chave.split(" ", 1)
        caminho = caminho.removeprefix("/api/v1")
        partes.append(f"| `{metodo} {caminho}` | " + " | ".join(_celula(linha[p]) for p in PERSONAS) + " |")
    partes += ["", "## Notas por operação", ""]
    for chave in MATRIZ:
        if chave in NOTAS:
            metodo, caminho = chave.split(" ", 1)
            partes.append(f"- `{metodo} {caminho.removeprefix('/api/v1')}`: {NOTAS[chave]}")
    partes += ["", "## Divergências conhecidas da matriz proposta", ""]
    partes += [f"- {d}" for d in DIVERGENCIAS]
    partes += ["", "## Limites do teste", ""]
    partes += [f"- {limite}" for limite in LIMITES]
    return "\n".join(partes) + "\n"


if __name__ == "__main__":
    destino = Path(__file__).resolve().parents[3] / "docs" / "F06-matriz-autorizacao.md"
    destino.write_bytes(documento().replace("\n", "\r\n").encode("utf-8"))
    print(f"escrito: {destino.name}", file=sys.stderr)
