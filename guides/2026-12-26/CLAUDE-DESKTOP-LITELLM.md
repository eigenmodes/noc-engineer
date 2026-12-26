# Claude Desktop and Claude Code on a closed network, through LiteLLM

The goal is Claude Desktop (Chat and Code tabs) and the Claude Code CLI on work machines, with every model call going
to a LiteLLM gateway inside the network. There is no claude.ai sign-in, and conversations are stored on the user's
disk.

**What this does not do:** the model does not run inside the network. Claude models are served only by Anthropic,
AWS Bedrock, Google Vertex/Agent Platform and Microsoft Foundry. LiteLLM sits inside the network and forwards to one
of them, so the network needs one approved, controlled egress to that provider. That is a security decision, so make
it first.

Sources (check them before rollout, since settings change):
- https://claude.com/docs/third-party/claude-desktop/overview
- https://claude.com/docs/third-party/claude-desktop/gateway
- https://claude.com/docs/third-party/claude-desktop/gateway-requirements
- https://code.claude.com/docs/en/llm-gateway-connect
- https://code.claude.com/docs/en/gateways
- https://docs.litellm.ai/docs/proxy/client_setup/claude_desktop

The installer is not in this repo. It is Anthropic's software, it is large, and a copy here would go stale. Download
it from the official site, as described in step 2.

---

## 1. Decide the upstream (with security)

| Option | Upstream behind LiteLLM | Status |
|---|---|---|
| A | Amazon Bedrock / Google Vertex / Microsoft Foundry in the organization's own cloud account | Supported. Code and conversations stay inside; only model calls leave, to an account you control |
| B | Anthropic API | Supported. Model calls go to Anthropic under its commercial terms |
| C | The internal model (e.g. Kimi) through LiteLLM's format translation | **Not supported.** The gateway must pass caching, streaming, usage, errors, preserved thinking and MCP tool search. Expect broken features, and quality is the internal model's. Pilot only |

## 2. Download, and bring it into the network

1. On a machine with internet access, download the **latest** Claude Desktop for macOS or Windows from
   `https://claude.ai/download`. Older versions have no Third-Party Inference settings.
2. Check the installer's signature: on macOS, `codesign --verify --deep --strict -v`; on Windows, the file's Digital
   Signatures tab must show Anthropic. Record the version.
3. Move the installer in through the approved transfer channel. Updates come in the same way: the app's own update
   check cannot reach Anthropic from inside.
4. For the CLI (optional), install Claude Code on the internet machine using the official instructions, then move
   it in. See the Claude Code setup docs for an offline or managed install.

## 3. LiteLLM gateway

Requirements Claude Desktop checks:
- **HTTPS.** Claude Desktop rejects an `http://` gateway URL. Use a certificate the work machines trust.
- **The Anthropic Messages API** (`/v1/messages`) exposed by LiteLLM, with streaming.
- The other forwarding requirements in `gateway-requirements` (context-window header, Auto mode review, thinking,
  tool search). Go through the list once against your LiteLLM version.

A minimal `config.yaml` for option A with Bedrock. Model IDs and regions are placeholders: take the exact IDs your
AWS account has enabled.
```yaml
model_list:
  - model_name: claude-sonnet            # the name clients ask for
    litellm_params:
      model: bedrock/<bedrock model id or inference profile>
      aws_region_name: <region>
  - model_name: claude-haiku
    litellm_params:
      model: bedrock/<bedrock model id>
      aws_region_name: <region>
general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```
Issue one **virtual key** per user or team, rather than the master key. That gives you per-user budgets, model
access and logs.

## 4. Configure Claude Desktop (one machine first)

1. Open Claude Desktop. **Do not sign in.**
2. Help → Troubleshooting → **Enable Developer Mode**.
3. Developer → **Configure Third-Party Inference…**
4. In Connection, set **Inference provider** to **Gateway**. Then enter:
   - **Gateway base URL:** `https://litellm.<your domain>`
   - **API key:** the user's LiteLLM virtual key
   - **Models:** the `model_name`s from step 3, or turn on model discovery if your LiteLLM exposes it.
5. Send a message in Chat, and one in the Code tab. Both must answer, and the call must appear in LiteLLM's logs.

The equivalent managed keys (for MDM) include `inferenceProvider: gateway`, `inferenceGatewayBaseUrl` and
`inferenceGatewayApiKey`. The full list is in the configuration reference. Where a long-lived key in a profile is
not acceptable, use `inferenceCredentialHelper`: an executable that prints a fresh credential.

## 5. Roll out to everyone

When one machine works, click **Export** in the same window. You get a `.mobileconfig` file (macOS) or a `.reg` file
(Windows) for your MDM (Jamf, Intune, Group Policy). Users cannot edit a configuration that MDM delivers.

Users can still leave it by signing in to claude.ai. On a closed network that sign-in fails anyway; if the policy
must forbid it, check the configuration reference for the relevant key.

## 6. Claude Code CLI (terminal), without the app

The CLI reads the gateway from environment variables or managed settings. The app ignores these.
```bash
export ANTHROPIC_BASE_URL=https://litellm.<your domain>
export ANTHROPIC_AUTH_TOKEN=<virtual key>
claude          # then /status: "Anthropic base URL" must show the gateway
```
- **Corporate proxy:** if the network requires one, set `HTTPS_PROXY`, and put the gateway host in `NO_PROXY` so the
  CLI reaches it directly.
- **Other traffic:** Claude Code sends version checks and downloads directly to Anthropic, separately from the
  gateway. On a closed network, turn that traffic off with the variable named on the network-config page, and
  update by hand.
- **For the whole team**, distribute the base URL and credential with a managed settings file, so nobody types them.

## 7. Check before you call it done

- [ ] Chat, the Code tab and the CLI all answer, and each call appears in LiteLLM's logs, under the right virtual
      key.
- [ ] No traffic leaves the network except LiteLLM → the chosen provider. Check on the firewall.
- [ ] Conversations stay on the user's disk. There is no claude.ai account involved.
- [ ] An invalid key gives a clear error, and so does LiteLLM being down.
- [ ] The version is recorded, and there is an update procedure: download outside, check the signature, transfer.

**Rollback:** remove the MDM profile, or turn third-party inference off in the same window. The app goes back to
the normal sign-in screen.
