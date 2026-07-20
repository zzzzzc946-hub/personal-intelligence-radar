import { StatusBadge } from "../../components/StatusBadge";
import type { WorkbenchSettings } from "../settings/settings";
import { useFeedback } from "./api";
import type { EntityIdentity } from "./api";

export function FeedbackActions({ settings, identity }: { settings: WorkbenchSettings; identity: EntityIdentity }) {
  const feedback = useFeedback(settings, identity);

  return <>
    <div className="button-row feedback-actions"><button disabled={feedback.isPending} onClick={() => feedback.mutate("relevant")}>标记相关</button><button disabled={feedback.isPending} onClick={() => feedback.mutate("saved")}>保存素材</button><button disabled={feedback.isPending} onClick={() => feedback.mutate("dismissed")}>忽略</button></div>
    {feedback.isPending ? <StatusBadge status="pending" /> : null}
    {feedback.isSuccess ? <div className="operation-result"><StatusBadge status="success" /><span>Operation {feedback.data.operation_id}</span><code>{feedback.data.output_location}</code></div> : null}
    {feedback.isError ? <p role="alert">反馈提交失败，未更改当前状态。</p> : null}
  </>;
}
