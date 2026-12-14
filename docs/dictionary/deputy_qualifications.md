# deputy_qualifications

Uma linha por habilitação académica declarada no RegistoBiografico (CadHabilitacoes), com a legislatura do ficheiro de onde vem. A XVII é o registo atual; a pasta I é um instantâneo mais antigo do mesmo registo, não as biografias da legislatura I; a Constituinte, a II e a III são os registos históricos (docs/known-gaps.md).

Gerado a partir de `src/parlamento_aberto/models/schema.yml` por `uv run python -m parlamento_aberto.dictionary`. Não editar à mão.

Ficheiros da publicação: `deputy_qualifications.parquet` e `deputy_qualifications.csv.gz`.

## Colunas

| Coluna | Tipo | Descrição |
|---|---|---|
| `cadastro_id` | BIGINT | Id da pessoa, liga a deputies. |
| `biography_legislature` | VARCHAR | Legislatura do ficheiro do RegistoBiografico de onde vem a linha. |
| `qualification_id` | BIGINT | Id da habilitação no registo (HabId). |
| `description` | VARCHAR | Texto da habilitação (HabDes), sem espaços nas pontas. Nulo quando a AR não o publica. |
| `description_raw` | VARCHAR | Texto da habilitação (HabDes) tal como publicado, incluindo espaços nas pontas quando os há. |
| `type_code` | INTEGER | Código do tipo de habilitação (HabTipoId) tal como publicado, sem rótulo. |
| `status_code` | VARCHAR | Código do estado da habilitação (HabEstado) tal como publicado, sem rótulo. Nulo quando a AR não o publica. |

## Particularidades conhecidas

- A AR não documenta HabTipoId nem HabEstado. O mart guarda type_code e status_code tal como publicados, sem lhes atribuir um significado. Nos dados atuais aparecem os códigos 0 e 9 a 16, e C, F ou nulo, mas isso não é uma documentação da fonte.
- A ausência de uma linha não significa que a pessoa não tenha habilitações: só que aquele registo não declara nenhuma. "Sem habilitação declarada" não é o mesmo que "sem habilitação". No registo atual (XVII) só parte das pessoas tem pelo menos uma entrada.
- HabDes é texto livre. description tira só os espaços das pontas; description_raw mantém o texto publicado, incluindo um espaço no fim quando a AR o envia.
- HabId pode repetir-se de um registo para outro (a mesma pessoa na Constituinte e na II). A unicidade é a combinação de biography_legislature e qualification_id.
- As lacunas da própria fonte da AR estão em [lacunas conhecidas](../known-gaps.md).

## Construído a partir de

### stg_registo_biografico__qualifications

RegistoBiografico CadHabilitacoes, uma linha por habilitação declarada. A XVII e o instantâneo mais antigo guardado como I publicam uma lista; a Constituinte, a II e a III usam o formato mais antigo (chaves em camelCase, um invólucro SOAP que é um objeto ou uma lista).

| Coluna | Tipo | Descrição |
|---|---|---|
| `cadastro_id` | BIGINT | Id da pessoa, comum a todas as legislaturas e conjuntos de dados (CadId). |
| `qualification_id` | BIGINT | Id da habilitação no registo (HabId). |
| `description_raw` | VARCHAR | Texto da habilitação tal como publicado (HabDes), nulo quando a AR não o publica. |
| `type_code` | INTEGER | Código do tipo de habilitação (HabTipoId), tal como publicado. |
| `status_code` | VARCHAR | Código do estado da habilitação (HabEstado), tal como publicado, nulo quando a AR não o publica. |
| `legislature` | VARCHAR | Legislatura em numeração romana, a partir do caminho do ficheiro. |
| `source_file` | VARCHAR | Ficheiro normalizado de onde a linha foi lida, relativo a data/. |
