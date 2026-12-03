# Publicar a demonstração no Streamlit Community Cloud

Só dados fictícios. Não precisa de segredos, login Google nem planilha.

## 1. Subir o código no GitHub
1. Crie um repositório (privado, de preferência) em github.com → New repository.
2. Envie os arquivos desta pasta para a raiz do repositório (o arquivo `demo_cloud.py` deve ficar na raiz, ao lado de `app.py`).
   - Pelo site: **Add file → Upload files**, arraste o conteúdo da pasta (não a pasta em si) e clique em Commit.
   - Não suba arquivos `.db`.

## 2. Criar o app
1. Acesse https://share.streamlit.io e entre com a conta do GitHub.
2. **Create app → Deploy a public app from GitHub** (ou escolha o repositório privado, autorizando o acesso).
3. Preencha:
   - Repository: o seu repositório
   - Branch: `main`
   - **Main file path: `demo_cloud.py`**
4. Em **Advanced settings**, escolha **Python 3.12** (ou 3.13). Não precisa preencher Secrets.
5. **Deploy**. A primeira vez leva alguns minutos (instala as dependências).

## 3. Compartilhar
- Settings → Sharing: deixe o app privado e convide os testadores pelo e-mail, ou use o link público se preferir.
- No menu lateral do painel, em **Entrar como**, escolha o perfil (coordenação, líder geral, team leader, assistente).

## Atualizar depois
Suba a nova versão dos arquivos no GitHub (commit na branch `main`). O app se atualiza sozinho em instantes.

## Bom saber
- Os dados lançados na demonstração não são permanentes: quando o app reinicia ou "dorme" por inatividade, o banco fictício é recriado.
- Todos os testadores veem e alteram o mesmo banco.
