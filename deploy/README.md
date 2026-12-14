# Deploy VEDANTIX AI with Render and Cloudflare

This is a public educational hobby-project deployment using free services. The independent Ollama/Chroma mode remains available from the macOS launcher. The dedicated-VM configuration is documented in [self-hosting](SELF_HOSTED.md).

## Verified platform limits (December 14, 2026)

- [Render Free](https://render.com/docs/free): 512 MB RAM, [0.1 CPU](https://render.com/docs/compute-plans), 750 free instance hours shared per workspace per month, idle spin-down after 15 minutes, typically roughly one minute to wake, ephemeral filesystem. A free web service can be suspended for excessive outbound traffic or monthly resource use. Free services are intended for personal projects and demos, with no production availability guarantee. Keep the workspace on its free plan with no paid resources or payment method that permits overages. Existing free services share the allowance.
- [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/): 10,000 shared neurons/day, reset at 00:00 UTC. The account's free service stops when the quota is exhausted. The application reserves at most 9,000 neurons/day, leaving a margin for provider validation and overhead. The 100 questions/day app cap is reduced automatically if model/input/output costs require it. With the default pricing and limits, the estimate is 94 reserved neurons/question, yielding at most 95 questions/day. Actual provider usage must be checked on the Workers AI dashboard before publication; change the model or caps downward if observed usage is higher. Other applications using the same account reduce the allocation.
- [Cloudflare D1](https://developers.cloudflare.com/d1/platform/pricing/): 5 million reads/day, 100,000 writes/day, 5 GB total storage across up to 10 free databases. This project stores only aggregate counts and a daily HMAC of each source network, and uses a single atomic SQL statement to reserve both quotas. The D1 service persists across Render restarts. Shared addresses use a shared limit; one person cannot be reliably identified without a login. No user questions or answers are stored in D1.
- [Vectorize free](https://developers.cloudflare.com/vectorize/platform/pricing/): 5 million stored dimensions and 30 million queried dimensions/month. The 62,541 x 1,024 lecture vectors alone require 64,041,984 stored dimensions, so the entire corpus uses the repository's existing compact index instead. The full original Chroma index and ledger are approximately 745 MiB on disk; the cloud reader keeps compact center vectors and only selected lecture shards in RAM.

## 1. Eligible account authorization

An eligible adult account holder must own and manage these cloud services where a minor cannot enter the binding agreements. Render requires contractual capacity and prohibits use by anyone under 16. Cloudflare's account services and privacy policy are intended for adults. Review [Render terms](https://render.com/terms), [Cloudflare agreement](https://www.cloudflare.com/terms/) and [Cloudflare privacy policy](https://www.cloudflare.com/privacypolicy/). Complete actual account verification and security-sensitive approvals directly with the providers. Use free plans only; do not add a paid subscription, a paid model, a paid disk or a paid database.

## 2. Cloudflare setup

1. In the [Cloudflare dashboard](https://dash.cloudflare.com/), check Workers Free plan and existing daily AI usage.
2. Open Workers AI → Use REST API, create a restricted API token with Workers AI Read and Edit for the authorized account. The official [REST setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) explains the account ID and token. Copy credentials directly into Render Environment, not into GitHub or chat.
3. In Storage & Databases → D1, create one free database named `vedantix-usage`. Copy the database UUID. Create a second scoped API token with D1 write permission (which permits the documented SQL query endpoint); limit its access to the required account/database wherever supported. See the [D1 REST API](https://developers.cloudflare.com/api/d1/methods/query/) and [API token guide](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/).
4. The application creates its small `vedantix_daily` table on first use. It verifies storage availability without consuming inference neurons. The REST API has an account-level request rate limit; widget reads are cached and locally bounded. If storage is unavailable, AI requests are rejected so persistent limits cannot be bypassed.

## 3. Render setup

In the [Render dashboard](https://dashboard.render.com/), authorize the required GitHub repository and choose **New → Blueprint**, then the `render-cloud` release branch. The included `render.yaml` creates a single Python web service on `plan: free`. It provides managed HTTPS at the assigned `onrender.com` hostname, one Gunicorn worker and four HTTP threads, one active inference, and no paid disks or databases. The environment fields marked `sync: false` are entered securely in Render:

- `CLOUDFLARE_ACCOUNT_ID`
- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_D1_DATABASE_ID`
- `CLOUDFLARE_D1_TOKEN`

Render generates and retains the `VEDANTIX_QUOTA_SECRET` automatically. Do not rotate it casually because existing daily client buckets would change. Keep the account on the free tier. Verify the plan preview and resource totals before applying the Blueprint. See [Render Blueprint documentation](https://render.com/docs/blueprint-spec).

Builds install only the lightweight cloud requirements. The build compares ten actual Cloudflare BGE-M3 embeddings against the corresponding packed local passage vectors, checks their 1,024 dimensions, and requires a minimum cosine of .92 and mean of .95 before writing a build-local compatibility marker. No large model or Chroma package is installed on Render. The immutable snapshot and validation file travel with each build; D1 is durable outside Render. If verification fails, do not enable cloud chat. Investigate model preprocessing/quantization, compare retrieval quality on representative multilingual questions, and, if necessary, prepare a separately versioned Cloudflare-generated index within confirmed daily allocations. Keep the original source data and local embeddings intact.

For Gemma, the request explicitly disables its internal thinking mode to preserve the limited response budget for the actual educational answer. The two configured text models are with `CLOUDFLARE_CHAT_MODEL`: [Gemma 4 26B A4B IT](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/) (default, 9091/27273 neurons per million input/output tokens) and [Qwen 3.8 27B](https://developers.cloudflare.com/workers-ai/models/qwen3.8-27b/) (40909/290909 neurons per million input/output tokens). Qwen 3.5 4B was absent from the current official [Workers AI catalog](https://developers.cloudflare.com/workers-ai/models/). BGE-M3 costs 1075 neurons per million input tokens. Qwen 3.8 has a significantly lower daily question budget. These models are subject to account availability, quotas, and terms. No other model is selected automatically. Re-check the official pricing when changing model selection.

## 4. Public verification

- Confirm the actual endpoint `/healthz` is HTTP 200 and `/api/health` reports cloud mode, validated index, authenticated model metadata, and reachable D1. `/api/usage` should return the actual shared and network allowance.
- Run a real English, Hindi and Marathi question; check five ranked source cards, accurate titles, original timestamps and numbered citations. Test a filtered question and a follow-up. Compare the actual response with the cited passages. The original site design and source notices remain part of the public pages.
- Check provider neuron usage before and after several representative questions. Confirm the configured caps remain below actual free allocation. Stop when free capacity is exhausted rather than purchasing any tier.
- Test two separate networks, a restart/cold start, quiz with quota exhausted, upstream errors, forged forwarding headers and secret paths. Confirm quotas persist after redeploys. Verify real monthly usage and memory in the Render dashboard below the 512 MB limit. Do not artificially keep the free service awake.
- Verify public HTTPS with normal certificate validation, mobile/desktop, and the repository's local launcher. Record authenticated cloud-specific test outcomes and then publish the verified public URL in the README. The live service generates `/sitemap.xml` and `/robots.txt` using its real `RENDER_EXTERNAL_URL`. Verify site ownership and submit the sitemap through [Google Search Console](https://search.google.com/search-console/). Indexing and search ranking are not guaranteed, and the Free service may be asleep when Google crawls it.

Run automated local tests with `python -m unittest discover -s tests -v`. The tests use the actual bundled index, a simulated Cloudflare HTTP response and SQLite for the exact D1 quota SQL. They require no cloud credentials and do not establish live Cloudflare/Render availability.

### Local preflight results

The compact index returned five passages from the 2,000-lecture snapshot and used about 58 MiB peak resident memory in a Mac test (26 ms retrieval for one example). A local cloud-mode Gunicorn worker initialized the full snapshot at roughly 46 MiB RSS. Actual local BGE-M3 vectors matched ten stored packed passage vectors with mean cosine 0.9998; Cloudflare-provider similarity was verified in the Render build on December 14, 2026 (10 samples, mean and minimum 0.9998). Final Render CPU/RAM measurements remain deployment checks.
