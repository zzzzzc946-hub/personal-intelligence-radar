import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Database, Radio, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useSettings } from "../settings/SettingsContext";
import { UUID_PATTERN } from "../settings/settings";
import { bootstrapSetup, getSetupCatalog } from "./api";
import type { BootstrapRequest, SetupWorkspace } from "./api";

type Step = "workspace" | "knowledge" | "feeds" | "confirm";

const SETUP_DRAFT_KEY = "pir.setup.idempotency-key.v1";

const STEPS: Array<{ key: Step; label: string }> = [
  { key: "workspace", label: "工作空间" },
  { key: "knowledge", label: "知识" },
  { key: "feeds", label: "免费来源" },
  { key: "confirm", label: "确认" },
];

function initialStep(workspace: SetupWorkspace | undefined): Step {
  if (!workspace) return "workspace";
  if (workspace.needs_profile || !workspace.knowledge_sources.length) return "knowledge";
  if (workspace.needs_sources) return "feeds";
  return "confirm";
}

function setupIdentity() {
  const saved = localStorage.getItem(SETUP_DRAFT_KEY);
  if (saved && UUID_PATTERN.test(saved)) return saved;
  const created = crypto.randomUUID();
  localStorage.setItem(SETUP_DRAFT_KEY, created);
  return created;
}

function resultWorkspace(result: Awaited<ReturnType<typeof bootstrapSetup>>, name: string): SetupWorkspace {
  return {
    id: result.workspace_id,
    name,
    industry: null,
    profile_draft_id: result.profile_draft_id,
    knowledge_sources: [{ id: result.knowledge_source_id, kind: "markdown", name: "本地知识", enabled: true }],
    rss_sources: result.rss_source_ids.map((id) => ({ id, kind: "rss", name: "RSS", enabled: true })),
    platform_sources: [],
    ready: result.ready,
    needs_profile: false,
    needs_sources: result.rss_source_ids.length === 0,
  };
}

export function OnboardingPage({ partialWorkspace }: { partialWorkspace?: SetupWorkspace }) {
  const { selectWorkspace } = useSettings();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<Step>(() => initialStep(partialWorkspace));
  const [idempotencyKey] = useState(setupIdentity);
  const [workspaceName, setWorkspaceName] = useState(partialWorkspace?.name ?? "我的情报雷达");
  const [industry, setIndustry] = useState(partialWorkspace?.industry ?? "");
  const [knowledgePath, setKnowledgePath] = useState("");
  const [selectedFeeds, setSelectedFeeds] = useState<string[]>([]);
  const [customRss, setCustomRss] = useState("");
  const stageHeading = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);
  const catalog = useQuery({ queryKey: ["setup", "catalog"], queryFn: getSetupCatalog });
  const mutation = useMutation({
    mutationFn: bootstrapSetup,
    onSuccess(result) {
      selectWorkspace(resultWorkspace(result, workspaceName.trim()));
      localStorage.removeItem(SETUP_DRAFT_KEY);
      void queryClient.invalidateQueries({ queryKey: ["setup", "state"] });
    },
  });
  const stepIndex = STEPS.findIndex((item) => item.key === step);
  const request: BootstrapRequest = {
    idempotency_key: idempotencyKey,
    workspace_name: workspaceName.trim(),
    industry: industry.trim() || null,
    knowledge_path: knowledgePath.trim() || null,
    rss_catalog_keys: selectedFeeds,
    custom_rss_urls: customRss.split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
  };

  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    stageHeading.current?.focus();
  }, [step]);

  if (mutation.isSuccess) {
    return (
      <section className="setup-complete" aria-live="polite">
        <span className="setup-complete-icon"><Check aria-hidden="true" size={26} /></span>
        <p className="eyebrow">READY</p>
        <h1>本地雷达已准备好</h1>
        <p>工作空间、知识档案与免费来源已经建立。今日情报会在首次同步后出现。</p>
        <button className="button-primary" type="button" onClick={() => window.location.assign("/")}>进入今日情报</button>
      </section>
    );
  }

  return (
    <section className="setup-page">
      <header className="setup-intro">
        <p className="eyebrow">LOCAL FIRST</p>
        <h1>{partialWorkspace ? `继续配置${partialWorkspace.name}` : "创建你的情报雷达"}</h1>
        <p>建立本地工作空间，接入只读知识，并选择公开免费来源。</p>
      </header>

      <ol className="setup-progress" aria-label="配置进度">
        {STEPS.map((item, index) => (
          <li key={item.key} className={index === stepIndex ? "active" : index < stepIndex ? "done" : ""} aria-current={index === stepIndex ? "step" : undefined}>
            <span>{index < stepIndex ? <Check aria-hidden="true" size={15} /> : index + 1}</span>
            {item.label}
          </li>
        ))}
      </ol>

      <div className="setup-stage">
        {step === "workspace" && (
          <div className="setup-stage-copy">
            <Database aria-hidden="true" size={22} />
            <div><p className="eyebrow">STEP 1</p><h2 ref={stageHeading} tabIndex={-1}>定义工作空间</h2><p>名称会出现在工作台顶部，可稍后切换其他空间。</p></div>
            <label>工作空间名称<input value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} maxLength={200} autoFocus /></label>
            <label>关注领域（可选）<input value={industry} onChange={(event) => setIndustry(event.target.value)} maxLength={200} placeholder="例如：内容科技、消费品牌" /></label>
          </div>
        )}
        {step === "knowledge" && (
          <div className="setup-stage-copy">
            <BookOpen aria-hidden="true" size={22} />
            <div><p className="eyebrow">STEP 2</p><h2 ref={stageHeading} tabIndex={-1}>连接你的知识</h2><p>留空会创建一份本地档案；已有 Markdown 始终只读。</p></div>
            <label>Markdown 文件或目录（可选）<input value={knowledgePath} onChange={(event) => setKnowledgePath(event.target.value)} placeholder="/Users/you/Documents/notes" /></label>
            <p className="setup-note">PIR 不会移动、重命名或修改你的 Markdown 文件。</p>
          </div>
        )}
        {step === "feeds" && (
          <div className="setup-stage-copy">
            <Radio aria-hidden="true" size={22} />
            <div><p className="eyebrow">STEP 3</p><h2 ref={stageHeading} tabIndex={-1}>选择免费来源</h2><p>这里只登记来源，不会在配置过程中联网抓取。</p></div>
            {catalog.isPending && <p>正在读取来源目录</p>}
            {catalog.isError && <p role="alert">免费来源目录暂时不可用，你仍可添加自定义 RSS。</p>}
            <div className="feed-list">
              {catalog.data?.map((feed) => (
                <label className="feed-choice" key={feed.key}>
                  <input type="checkbox" checked={selectedFeeds.includes(feed.key)} onChange={(event) => setSelectedFeeds((current) => event.target.checked ? [...current, feed.key] : current.filter((key) => key !== feed.key))} />
                  <span><strong>{feed.name}</strong><small>{feed.category} · {feed.language.toUpperCase()}</small></span>
                </label>
              ))}
            </div>
            <label>自定义 RSS（可选）<textarea value={customRss} onChange={(event) => setCustomRss(event.target.value)} rows={3} placeholder="每行一个 HTTPS 地址" /></label>
          </div>
        )}
        {step === "confirm" && (
          <div className="setup-stage-copy">
            <Check aria-hidden="true" size={22} />
            <div><p className="eyebrow">STEP 4</p><h2 ref={stageHeading} tabIndex={-1}>确认你的本地雷达</h2><p>创建过程不会调用付费 Provider，也不会产生外部费用。</p></div>
            <dl className="setup-summary">
              <div><dt>工作空间</dt><dd>{workspaceName.trim()}</dd></div>
              <div><dt>关注领域</dt><dd>{industry.trim() || "未设置"}</dd></div>
              <div><dt>知识来源</dt><dd>{knowledgePath.trim() || "新建本地档案"}</dd></div>
              <div><dt>免费来源</dt><dd>{selectedFeeds.length + (request.custom_rss_urls?.length ?? 0)} 个</dd></div>
            </dl>
          </div>
        )}
      </div>

      {mutation.isError && <div role="alert">{mutation.error.message}</div>}
      <footer className="setup-actions">
        {stepIndex > 0 && <button type="button" disabled={mutation.isPending} onClick={() => setStep(STEPS[stepIndex - 1].key)}>上一步</button>}
        <span />
        {step === "workspace" && <button className="button-primary" type="button" disabled={!workspaceName.trim()} onClick={() => setStep("knowledge")}>下一步：知识</button>}
        {step === "knowledge" && <button className="button-primary" type="button" onClick={() => setStep("feeds")}>下一步：免费来源</button>}
        {step === "feeds" && <button className="button-primary" type="button" onClick={() => setStep("confirm")}>下一步：确认</button>}
        {step === "confirm" && <button className="button-primary" type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(request)}>{mutation.isPending ? "正在创建" : mutation.isError ? <><RotateCcw aria-hidden="true" size={16} />重试创建</> : "创建并进入雷达"}</button>}
      </footer>
    </section>
  );
}
