# Launch a loopback-only, dedicated Hindsight development instance.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:HINDSIGHT_API_HOST = '127.0.0.1'
$env:HINDSIGHT_API_PORT = '8888'
$env:HINDSIGHT_API_LLM_PROVIDER = 'none'
$env:HINDSIGHT_API_RETAIN_EXTRACTION_MODE = 'chunks'
$env:HINDSIGHT_API_EMBEDDINGS_PROVIDER = 'onnx'
$env:HINDSIGHT_API_EMBEDDINGS_ONNX_MODEL_ID = 'sentence-transformers/all-MiniLM-L6-v2'
$env:HINDSIGHT_API_EMBEDDINGS_ONNX_FILE = 'onnx/model_quint8_avx2.onnx'
$env:HINDSIGHT_API_RERANKER_PROVIDER = 'rrf'
$env:HINDSIGHT_API_DATABASE_URL = 'pg0://pagermind'
$env:HF_HOME = Join-Path $PSScriptRoot '.local/hf'
$env:HF_HUB_DISABLE_XET = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:PYTHONUTF8 = '1'
& .\.hindsight-env\Scripts\hindsight-api.exe --host 127.0.0.1 --port 8888
