import { PageHeader } from "./PageHeader";

export function PlaceholderPage({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <p className="muted">视图正在加载已合并的本地合同。</p>
    </>
  );
}
