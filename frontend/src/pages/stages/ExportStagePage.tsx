import { Link } from "react-router-dom";

import { formatDate } from "../../app/catalog";
import { useWorkspace } from "../../app/workspace";
import { SectionCard } from "../../components/SectionCard";

export function ExportStagePage() {
  const { busy, characters, exports, queueExport, segmentSummary, stageSummaries } = useWorkspace();

  return (
    <div className="stage-page">
      <SectionCard
        title="导出总览"
        subtitle="导出页专注于结果打包，不再和下载、角色、处理共用同一个切换区。"
        actions={
          <div className="section-actions">
            <button disabled={busy || segmentSummary.accepted === 0} type="button" onClick={() => void queueExport()}>
              导出已采纳片段
            </button>
            <Link className="ghost-link" to="/workspace/review">
              回到复核阶段
            </Link>
          </div>
        }
      >
        <div className="stage-page__headline-grid">
          <div className="hero-stat-card">
            <span>导出状态</span>
            <strong>{stageSummaries.export.value}</strong>
            <p>{stageSummaries.export.hint}</p>
          </div>
          <div className="hero-stat-card">
            <span>已采纳片段</span>
            <strong>{segmentSummary.accepted}</strong>
            <p>只有已采纳片段会进入最终训练数据集。</p>
          </div>
          <div className="hero-stat-card">
            <span>角色目录</span>
            <strong>{characters.length}</strong>
            <p>导出会按角色生成目录，并附带 manifest 与 CSV。</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="导出记录" subtitle="保留导出目录、manifest 路径和 CSV 路径，便于后续追踪数据来源。">
        <div className="card-grid">
          {exports.map((bundle) => (
            <article key={bundle.id} className="mini-card mini-card--tall">
              <div className="mini-card__title">导出 #{bundle.id}</div>
              <div className="mini-card__body">{formatDate(bundle.created_at)}</div>
              <div className="path-list">
                <span>{bundle.export_dir}</span>
                <span>{bundle.manifest_path}</span>
                <span>{bundle.csv_path}</span>
              </div>
            </article>
          ))}
          {exports.length === 0 ? <div className="empty-note">还没有导出记录。</div> : null}
        </div>
      </SectionCard>
    </div>
  );
}
