# Spec Delta

## MODIFIED Requirements

### Requirement: Porta restrita ao localhost por padrão
O compose MUST publicar a porta da API e a do widget somente em `127.0.0.1` por padrão. Ele MUST só publicá-las em outros endereços se `BACKEND_HOST` ou `WIDGET_HOST` forem alterados de forma explícita. A chave de administração protege as rotas do restaurante, mas não substitui essa restrição.

#### Scenario: Acesso pela rede
- **WHEN** o ambiente sobe com a configuração padrão e outro computador da mesma rede tenta acessar a porta da API
- **THEN** a conexão é recusada

#### Scenario: Widget acessado pela rede
- **WHEN** o ambiente sobe com a configuração padrão e outro computador da mesma rede tenta acessar a porta do widget
- **THEN** a conexão é recusada
