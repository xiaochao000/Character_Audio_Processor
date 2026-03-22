import { formatDate } from "../app/catalog";
import { LogEntry } from "../app/workspace";

type ActivityLogProps = {
  title?: string;
  errorMessage: string | null;
  logs: LogEntry[];
  emptyText?: string;
};

export function ActivityLog({
  title = "活动日志",
  errorMessage,
  logs,
  emptyText = "暂无日志",
}: ActivityLogProps) {
  return (
    <section className="center-panel center-panel--log">
      <div className="log-title">{title}</div>
      {errorMessage ? <div className="error-banner">{errorMessage}</div> : null}
      <div className="log-list">
        {logs.map((log) => (
          <div key={log.id} className="log-item">
            <span>{formatDate(log.createdAt)}</span>
            <span>{log.message}</span>
          </div>
        ))}
        {logs.length === 0 ? <div className="empty-note">{emptyText}</div> : null}
      </div>
    </section>
  );
}
