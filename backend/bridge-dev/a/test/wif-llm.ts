import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { MockLanguageModelV4 } from "ai/test";
import { generateScenarios } from "../src/generate.js";
import { geminiProvider, isGemini, resetGeminiProvider, resolveModel } from "../src/llm.js";
import { WorkerInputSchema } from "../src/schema.js";
import { clearWifTokenCache, createWifAuthClient, getActiveOidcToken } from "../src/wif.js";

function withEnv(overrides: Record<string, string | undefined>, fn: () => Promise<void> | void): Promise<void> | void {
  const prev = new Map<string, string | undefined>();
  for (const [k, v] of Object.entries(overrides)) {
    prev.set(k, process.env[k]);
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  const restore = () => {
    for (const [k, v] of prev.entries()) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
    resetGeminiProvider();
  };
  try {
    const out = fn();
    if (out && typeof (out as Promise<void>).then === "function") {
      return (out as Promise<void>).finally(restore);
    }
    restore();
    return out;
  } catch (err) {
    restore();
    throw err;
  }
}

// 1) OIDC token priority: VERCEL_OIDC_TOKEN > MODAL_IDENTITY_TOKEN_FILE > MODAL_IDENTITY_TOKEN
{
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "napda-a-wif-"));
  const tokFile = path.join(tmpDir, "modal_oidc");
  try {
    fs.writeFileSync(tokFile, "eyJ.modal.file\n", "utf8");
    assert.equal(
      getActiveOidcToken({
        env: { VERCEL_OIDC_TOKEN: "eyJ.vercel", MODAL_IDENTITY_TOKEN_FILE: tokFile, MODAL_IDENTITY_TOKEN: "eyJ.modal" },
      }),
      "eyJ.vercel"
    );
    assert.equal(
      getActiveOidcToken({
        env: { MODAL_IDENTITY_TOKEN_FILE: tokFile, MODAL_IDENTITY_TOKEN: "eyJ.modal" },
      }),
      "eyJ.modal.file"
    );
    assert.equal(
      getActiveOidcToken({
        env: { MODAL_IDENTITY_TOKEN: "eyJ.modal" },
      }),
      "eyJ.modal"
    );
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
  console.log("OK A getActiveOidcToken");
}

// 2) STS -> IAM Credentials exchange with mocked fetch
{
  clearWifTokenCache();
  const seenUrls: string[] = [];
  const fakeFetch: typeof fetch = async (input) => {
    const url = typeof input === "string" ? input : input.toString();
    seenUrls.push(url);
    if (url === "https://sts.googleapis.com/v1/token") {
      return new Response(JSON.stringify({ access_token: "sts.tok" }), { status: 200 });
    }
    return new Response(
      JSON.stringify({
        accessToken: "ya29.modal-a-wif",
        expireTime: new Date(Date.now() + 3600_000).toISOString(),
      }),
      { status: 200 }
    );
  };
  const authClient = createWifAuthClient({
    provider: "projects/94766443061/locations/global/workloadIdentityPools/vercel-napda-pool/providers/modal-dltldn333",
    serviceAccountEmail: "napda-vercel-wif@gentle-voltage-464223-h6.iam.gserviceaccount.com",
    env: { MODAL_IDENTITY_TOKEN: "eyJ.modal.jwt" },
    fetchImpl: fakeFetch,
  });
  const first = await authClient.getAccessToken();
  const second = await authClient.getAccessToken();
  assert.equal(first.token, "ya29.modal-a-wif");
  assert.equal(second.token, "ya29.modal-a-wif");
  assert.equal(seenUrls.length, 2, "cached token should avoid repeat STS/IAM calls");
  console.log("OK A createWifAuthClient");
}

// 3) resolveModel() selects Vertex AI WIF without GEMINI_API_KEY, AI Studio with GEMINI_API_KEY, and Anthropic otherwise
await withEnv(
  {
    GEMINI_API_KEY: undefined,
    GOOGLE_GENERATIVE_AI_API_KEY: undefined,
    GOOGLE_VERTEX_API_KEY: undefined,
    GOOGLE_GENAI_USE_VERTEXAI: "true",
    GOOGLE_CLOUD_PROJECT: "gentle-voltage-464223-h6",
    GOOGLE_CLOUD_LOCATION: "global",
    GCP_WORKLOAD_IDENTITY_PROVIDER:
      "projects/94766443061/locations/global/workloadIdentityPools/vercel-napda-pool/providers/modal-dltldn333",
    GCP_SERVICE_ACCOUNT_EMAIL: "napda-vercel-wif@gentle-voltage-464223-h6.iam.gserviceaccount.com",
    MODAL_IDENTITY_TOKEN: "eyJ.modal.jwt",
  },
  () => {
    resetGeminiProvider();
    assert.equal(isGemini("gemini-4-hydrogen"), true);
    assert.equal(isGemini("claude-opus-5-5"), false);

    const model = resolveModel("gemini-4-hydrogen");
    assert.equal(typeof model, "object");
    assert.equal((model as { modelId?: string }).modelId, "gemini-4-hydrogen");
    assert.match(String((model as { provider?: string }).provider ?? ""), /vertex/i);
    const prov = geminiProvider();
    assert.equal(typeof prov.tools.googleSearch, "function");

    const claude = resolveModel("claude-opus-5-5");
    assert.equal((claude as { modelId?: string }).modelId, "claude-opus-5-5");
    assert.match(String((claude as { provider?: string }).provider ?? ""), /anthropic/i);
    console.log("OK A resolveModel Vertex WIF + Anthropic");
  }
);

// 4) AI Studio fallback when GOOGLE_GENAI_USE_VERTEXAI is unset
await withEnv(
  {
    GOOGLE_GENAI_USE_VERTEXAI: undefined,
    GEMINI_API_KEY: "AIzaDummyStudioKeyForTest",
  },
  () => {
    resetGeminiProvider();
    const model = resolveModel("gemini-4-neon");
    assert.equal((model as { modelId?: string }).modelId, "gemini-4-neon");
    assert.match(String((model as { provider?: string }).provider ?? ""), /google/i);
    console.log("OK A resolveModel AI Studio");
  }
);

// 5) generateScenarios tracks A_MODEL / A_IDEA_MODEL and step token usage
const reply = (obj: unknown, inT = 700, outT = 300) => ({
  content: [{ type: "text" as const, text: JSON.stringify(obj) }],
  finishReason: { unified: "stop" as const, raw: "end_turn" },
  usage: {
    inputTokens: { total: inT, noCache: inT, cacheRead: 0, cacheWrite: 0 },
    outputTokens: { total: outT, text: outT, reasoning: 0 },
  },
  warnings: [],
});

await withEnv(
  {
    A_MODEL: "gemini-4-hydrogen",
    A_IDEA_MODEL: "",
  },
  async () => {
    const input = WorkerInputSchema.parse(JSON.parse(fs.readFileSync("examples/01_worker-input.scenarios.json", "utf8")));
    const mockModel = new MockLanguageModelV4({
      doGenerate: [
        reply({
          abstract_law: "겉만 덮으면 안쪽 압력이 터진다",
          core_verified_fact: "빨간 원판이 0 방향으로 서서히 줄어든다",
          product_taboo_keywords: ["타이머", "시계", "원판", "뽀모도로"],
          category_taboo_keywords: ["공부", "집중", "책상"],
          reference_surface_taboo: [],
        }),
        reply({
          hook_title: "압력 금고 실험",
          a_genre_archetype: "extreme_physics_experiment",
          visual_style: "blender_3d_physics",
          silence_gap_sec: 0.25,
          pre_twist_beats: [
            { order: 1, role: "어긋난 시작", duration_sec: 3.0, visual: "금고 문", narration: "겉만 잠갔습니다.", caption: "겉만 잠그면" },
            { order: 2, role: "빌드업", duration_sec: 3.5, visual: "압력 게이지", narration: "안쪽 압력이 터집니다.", caption: "압력이 폭발" },
            { order: 3, role: "패턴 인터럽트", duration_sec: 1.5, visual: "정지", narration: "", caption: "정적" },
          ],
        }),
        reply({
          payoff_beat: {
            duration_sec: 4.0,
            visual: "빨간 원판이 줄어드는 클로즈업",
            narration: "남은 면적이 바로 보입니다.",
            caption: "남은 면적이 보입니다",
          },
          replacement_test_note: "다른 제품에도 이식 가능",
        }),
      ],
    });
    const run = await generateScenarios(input, { model: mockModel });
    assert.equal(run.modelId, "gemini-4-hydrogen");
    assert.equal(run.ideaModelId, "gemini-4-hydrogen");
    assert.equal(run.steps.length, 3);
    assert.deepEqual(
      run.steps.map((s) => [s.step, s.model, s.inputTokens, s.outputTokens]),
      [
        ["abstract", "gemini-4-hydrogen", 700, 300],
        ["ideate_1_1", "gemini-4-hydrogen", 700, 300],
        ["bridge_1_1", "gemini-4-hydrogen", 700, 300],
      ]
    );
    console.log("OK A generateScenarios step usage & A_MODEL resolution");
  }
);
