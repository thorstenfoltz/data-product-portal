---
id: installation
title: Installation Guide
description: How to install and run the Data Product Portal
sidebar_position: 2
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Installation Guide

In this guide we describe how to install Portal in a production like environment.
If your goal is to quickly try out portal locally, take a look at our [local setup](../getting-started/installation.md)

## Production Installation

The portal consists of two main services:
- A **backend**
- A **frontend**

Both ship in a single Docker image that can be deployed in Kubernetes via our Helm chart.

### Helm Chart

A code of the Helm chart is available [here](https://github.com/conveyordata/data-product-portal/tree/main/helm) and the chart is hosted at:

```bash
oci://public.ecr.aws/conveyordata/helm
```

Update your `values.yaml` to match your environment. By default, images will use the appropriate tag for the chart version — **do not override unless necessary**.

#### Database

Requirements:
- Postgres version 17 or higher
- PGVector extension available, minimum version 0.8.0. This is supported by most cloud vendors ([AWS](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-extensions.html#postgresql-extensions-17x), [Azure](https://learn.microsoft.com/en-us/azure/postgresql/extensions/concepts-extensions-versions#vector) and [GCP](https://docs.cloud.google.com/sql/docs/postgres/extensions#miscellaneous-extensions).

We recommend using a managed database service.

The backend logs in to the database in one of two ways, set with `POSTGRES_AUTH_MODE`:

| Setting              | Default    | Meaning                                                                                                                                                                                                 |
|----------------------|------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `POSTGRES_AUTH_MODE` | `password` | `password` sends `POSTGRES_PASSWORD`. `azure` asks Microsoft Entra ID for a short-lived token for every new connection and sends that as the password.                                                  |
| `POSTGRES_PASSWORD`  |            | Required with `password`. Leave it empty to let the database driver read the password from the file in `PGPASSFILE`. Not used with `azure`.                                                             |
| `AZURE_CLIENT_ID`    |            | Only with `azure`. The client id of the user-assigned managed identity to log in with, when the host has more than one. This is the standard Azure SDK variable; AKS workload identity sets it for you. |

For Azure Database for PostgreSQL with Microsoft Entra authentication, set `POSTGRES_AUTH_MODE=azure`, set `POSTGRES_USER` to the database user of the backend's identity and require TLS with `PGSSLMODE=require`. In the Helm chart these are `database.auth_mode` and `database.sslmode`. How to enable Entra authentication on the server and create that user is described in [Microsoft's documentation](https://learn.microsoft.com/en-us/azure/postgresql/security/security-entra-configure).

For other token sources, such as HashiCorp Vault or a cloud IAM sidecar, let them write the password to a [password file](https://www.postgresql.org/docs/current/libpq-pgpass.html), point `PGPASSFILE` to it and leave `POSTGRES_PASSWORD` empty. The driver reads the file for every new connection, so a refreshed password is picked up without a restart.

`AZURE_CLIENT_ID`, `PGSSLMODE` and `PGPASSFILE` are read by the Azure SDK and the database driver, not by the portal, so set them as environment variables of the backend container. A `.env` file does not reach the driver.

##### Switching an existing installation to token login

A token logs in as the identity it belongs to, so the database user usually changes too. The existing tables belong to the old password user, and the new user can't read them or run migrations until it has the same rights. Switch in this order:

1. Let the database accept both password and token logins while you switch.
2. Create a database user for the new identity and give it the rights of the old user, for example by making it a member of the old user's role.
3. Deploy the portal with the new `POSTGRES_AUTH_MODE` and `POSTGRES_USER`.
4. Once every backend instance runs with the new settings, you can turn off password login.

Until step 4 you can roll back by deploying with the old `POSTGRES_USER` and `POSTGRES_PASSWORD`.

#### Host

A dedicated hostname is required for running a production setup of Portal.
Both the backend and the frontend components need this as an environment variable to ensure communication between the services is possible.
Adjust the **host** value in the `values.yaml`

#### Ingress

Ingress is enabled by default. You must provide correct annotations for your platform (e.g., AWS Load Balancer Controller).

#### Service Account

A default Kubernetes service account is included.
To enable **AWS integrations**, link this with **IRSA** ([IAM Roles for Service Accounts](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)).

#### OIDC

Enable OIDC by supplying credentials via `values.yaml`. You’ll need:
- A configured OIDC provider (e.g., [AWS Cognito](https://aws.amazon.com/cognito/))
- Client ID and secret

Linking with OIDC is recommended. If OIDC is not configured all users will be authenticated as the same user.
This user can be configured using the environment variable `DEFAULT_USERNAME`.
When not specified, the default user is *john.scientist@pharma.com*.

#### API keys
If you enable the `api_key` in the `values.yaml` and pass a `key` you define it is possible to connect to the API with this key. This key has full admin access. Use it wisely.

#### Conveyor

To enable Conveyor integration:
- Pass your **Conveyor API key and secret** in `values.yaml`
- Ensure the keys belong to a **CI/CD system user**

#### Assistant

The [assistant](../user-guide/assistant.md) answers users' questions about the portal. It needs an AI model from a provider with an OpenAI-compatible chat completions API, and the model has to support `tools` and `tool_choice`. Until both a key and a model are set, the assistant stays visible and tells users that it is not set up. How to get a key and choose a model is described in the [assistant README](https://github.com/conveyordata/data-product-portal/blob/main/backend/app/assistant/README.md).

| Setting                        | Helm value                     | Default                        | Meaning                                                                                              |
|--------------------------------|--------------------------------|--------------------------------|------------------------------------------------------------------------------------------------------|
| `ASSISTANT_API_KEY`            | `assistant.api_key`            |                                | Key for the AI provider.                                                                             |
| `ASSISTANT_MODEL`              | `assistant.model`              |                                | Name of the model, as the provider spells it.                                                        |
| `ASSISTANT_BASE_URL`           | `assistant.base_url`           | `https://openrouter.ai/api/v1` | Address of the provider's API.                                                                       |
| `ASSISTANT_REASONING_EFFORT`   | `assistant.reasoning_effort`   |                                | Sent as `reasoning_effort` when set. Some models only support tools with `none`.                     |
| `ASSISTANT_QUESTIONS_PER_HOUR` | `assistant.questions_per_hour` | `30`                           | Questions one user can ask per hour, across all backend replicas.                                    |
| `ASSISTANT_TIMEOUT_SECONDS`    | `assistant.timeout_seconds`    | `60`                           | How long one question can take in total. Keep it below the timeout of your ingress or load balancer. |

Questions, and what the assistant looks up to answer them, are sent to this provider. They can contain names, email addresses and metadata of everything the user can see, including Hidden Data Products they are a Member of. Check that your agreement with the provider covers this before you turn the assistant on. Every user has to agree once per model and provider, and again after you change either. See [Privacy](../user-guide/assistant.md#privacy).

##### Monitoring the assistant

The backend logs one line per question, without the question or the answer:

```text
[Assistant] question=<id> model=<model> outcome=answered steps=3 input_tokens=9120 output_tokens=210 duration_ms=4300
```

The same numbers are in the table `assistant_questions`, together with who asked and whether they found the answer helpful. `outcome` is one of:

| Outcome     | Meaning                                                                          |
|-------------|----------------------------------------------------------------------------------|
| `answered`  | The user got an answer.                                                          |
| `declined`  | The question was not about the portal.                                           |
| `no_answer` | The model did not come to an answer within its maximum number of steps.          |
| `timed_out` | The question took longer than `ASSISTANT_TIMEOUT_SECONDS`.                       |
| `failed`    | The provider returned an error or could not be reached. The backend log has why. |

An empty outcome means the question is still running, or the backend stopped while answering it. Usage, cost drivers and quality per day:

```sql
SELECT
    asked_at::date AS day,
    model,
    count(*) AS questions,
    count(DISTINCT user_id) AS users,
    count(*) FILTER (WHERE outcome NOT IN ('answered', 'declined')) AS failed,
    count(*) FILTER (WHERE helpful) AS helpful,
    count(*) FILTER (WHERE NOT helpful) AS not_helpful,
    sum(input_tokens) AS input_tokens,
    sum(output_tokens) AS output_tokens
FROM assistant_questions
GROUP BY day, model
ORDER BY day DESC;
```

#### CLI

A standalone CLI tool is available for interacting with the portal. You can find the executable and instructions in the CLI documentation.
