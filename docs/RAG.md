# How Resolve grounds a recommendation

Resolve passes only documents from the authenticated ticket's organization to its retrieval engine. It ranks bounded passages using BM25-style term weighting, title matches, normalized term overlap and exact error identifiers. It penalizes competing error identifiers (for example, Redis and payment failures can both show HTTP 503). An optional local embedding model re-ranks a bounded candidate set.

The default is **offline, deterministic retrieval and extraction**, not an LLM call. Resolve shows a likely prior cause, exact supporting excerpts, and checks quoted from the primary source. A log may corroborate a close match, but it does not by itself justify remediation. Weak or conflicting evidence leads to an abstention. The displayed confidence is a retrieval-support heuristic, not a calibrated probability or proof that the current incident has the same root cause.

Recommendations do not run commands, apply fixes, or contact production systems. Text is untrusted: common embedded prompt directives are omitted, obvious secrets are redacted, and obviously destructive instructions are excluded from recommendations. This is defense in depth, not a general-purpose DLP scanner. Remove sensitive information before ingesting real tickets, and review proposed changes through your normal approval workflow.

## Run the benchmark

From the repository root:

```bash
python -m backend.rag_eval
python -m unittest discover -s tests -p test_rag.py
```

Results on eight **synthetic fixtures**, including two sources sharing HTTP 503:

| Measure | Raw term frequency | Resolve weighted lexical |
| --- | ---: | ---: |
| Recall@1 (6 cases with a known source) | 50% | 100% |
| Recall@3 | 100% | 100% |
| Mean reciprocal rank | 0.75 | 1.00 |

The default engine returned the correct cited source **and** expected verification/remediation step in 6/6 supported cases and abstained in 2/2 unsupported cases. The exact demo checkout flow also has its own test: use the Redis retrospective, corroborate with the log, and do not use the misleading payments incident. These intentionally small fixtures validate behavior, not real-ticket accuracy. For a deployment, measure top-k retrieval, citation correctness, abstention precision, and time to a reviewer-confirmed action on a held-out, access-approved corpus.

## Optional: real local semantic retrieval

The default dependencies and server never download a model. To explicitly install and run a tested CPU-only encoder:

```bash
python -m pip install onnxruntime==1.32.0 tokenizers==0.23.3
model_dir="$HOME/.cache/resolve/minilm"
mkdir -p "$model_dir"
revision=1110a243fdf4706b3f48f1d95db1a4f5529b4d41
base="https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/$revision"
curl -fL "$base/onnx/model_quint8_avx2.onnx?download=true" -o "$model_dir/model.onnx"
curl -fL "$base/tokenizer.json" -o "$model_dir/tokenizer.json"
(
  cd "$model_dir"
  printf '%s\n' \
    'b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21  model.onnx' \
    'be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037  tokenizer.json' \
    | sha256sum -c -
)
export RESOLVE_EMBEDDING_MODEL="$model_dir"
python -m backend.rag_eval
```

The verified [MiniLM ONNX artifact](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) is Apache-2.0, approximately 23 MB, and optimized for x86-64 AVX2. The adapter accepts compatible MiniLM exports with `last_hidden_state` output and a local `tokenizer.json`. If the files, dependencies, or CPU backend are unavailable, Resolve falls back to labeled lexical mode. The same synthetic 6/6 grounded diagnoses and 2/2 abstentions passed on actual ONNX inference. At large corpus sizes, move passage indexing and vector search out of the request path rather than raising the present candidate caps. The 3,000-passage request budget is shared between documents, retaining the strongest query-matching passages in each source so newer documents cannot crowd out older sources.

## Optional: real local model-assisted evidence selection

Point to an OpenAI-compatible model that you run on the same machine at `/v1/chat/completions`. Only loopback endpoints are accepted. The model receives the ticket and a few already-authorized, sanitized candidate extracts. It is asked for one bounded JSON candidate index, not a freeform diagnosis. Resolve validates the index, preserves source quotes, and falls back to deterministic selection on invalid output, server errors, or timeouts. If you configure a loopback proxy, ensure it does not forward tickets to a remote service.

The actual tested pair was [llama.cpp build b13710](https://github.com/ggml-org/llama.cpp/releases/tag/b13710) and [SmolLM2-135M-Instruct Q4_K_M GGUF](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/tree/09816acd5d99df7be770d85ea30822623dab342c) (Apache-2.0, approximately 105 MB; SHA-256 `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d`). Example verified Linux x86-64 download:

```bash
curl -fLO https://github.com/ggml-org/llama.cpp/releases/download/b13710/llama-b13710-bin-ubuntu-x64.tar.gz
curl -fL 'https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/09816acd5d99df7be770d85ea30822623dab342c/SmolLM2-135M-Instruct-Q4_K_M.gguf?download=true' \
  -o SmolLM2-135M-Instruct-Q4_K_M.gguf
printf '%s\n' \
  '6ba5cdcfdaba4168a839c376a87619314eaa0fa2722d8e2653572556d8387c1c  llama-b13710-bin-ubuntu-x64.tar.gz' \
  '2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d  SmolLM2-135M-Instruct-Q4_K_M.gguf' \
  | sha256sum -c -
tar xzf llama-b13710-bin-ubuntu-x64.tar.gz
```

Run the extracted `llama-server`:

```bash
llama-server --host 127.0.0.1 --port 17944 --model /path/to/SmolLM2-135M-Instruct-Q4_K_M.gguf \
  --alias resolve-local --threads 2 --ctx-size 2048 --parallel 1 --n-gpu-layers 0 \
  --cors-origins http://127.0.0.1:17944
```

In a separate terminal on the same machine:

```bash
export RESOLVE_LOCAL_MODEL_URL=http://127.0.0.1:17944
export RESOLVE_LOCAL_MODEL=resolve-local
# If your server is configured with an API key, set RESOLVE_LOCAL_MODEL_KEY
# through the same secret-management mechanism used for the application.
python -m backend.rag_eval
```

On the synthetic fixture run with both local models, all six supported cases still returned the correct source and step and both unsupported cases abstained. That CPU-only run spent 4.453 seconds across eight diagnosis calls (including model initialization): six `hybrid-local-model-assisted` responses, one hybrid abstention before model generation, and one empty-query lexical abstention. This is a measured synthetic run, not a latency guarantee. No paid inference or outbound provider call was involved. In containers, the model must be in the app's network namespace to remain loopback-local. Do not expose an unauthenticated model server on a public interface.
