export type StageKey = "download" | "process" | "characters" | "review" | "export";

export type StageDefinition = {
  key: StageKey;
  label: string;
  path: string;
  routeSuffix: string;
  headline: string;
  description: string;
};

export const stageDefinitions: StageDefinition[] = [
  {
    key: "download",
    label: "下载",
    path: "/workspace/download",
    routeSuffix: "/download",
    headline: "音频下载控制台",
    description: "保留三栏下载工作台，负责剧集发现后的批量下载、插队、暂停和手动导入。",
  },
  {
    key: "process",
    label: "处理",
    path: "/workspace/process",
    routeSuffix: "/process",
    headline: "模型处理流水线",
    description: "查看 discover 到 score 的阶段状态，统一触发整批处理并跟踪任务进度。",
  },
  {
    key: "characters",
    label: "角色",
    path: "/workspace/characters",
    routeSuffix: "/characters",
    headline: "角色声纹配置",
    description: "管理角色参考音频、阈值和声纹中心，为识别阶段提供稳定目标。",
  },
  {
    key: "review",
    label: "复核",
    path: "/workspace/review",
    routeSuffix: "/review",
    headline: "片段精修与复核",
    description: "筛选灰区片段，试听、裁边、拆分、改角色和改质量等级。",
  },
  {
    key: "export",
    label: "导出",
    path: "/workspace/export",
    routeSuffix: "/export",
    headline: "数据集导出",
    description: "按角色整理已采纳片段，并输出 manifest 与 CSV 清单。",
  },
];

export function getStageDefinition(stageKey: StageKey) {
  return stageDefinitions.find((stage) => stage.key === stageKey) ?? stageDefinitions[0];
}

export function formatDate(value: string | null | undefined) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN");
}

export function formatPercent(value: number) {
  return `${Math.round(value * 100)}%`;
}

export function getProjectStatusLabel(status: string) {
  switch (status) {
    case "idle":
      return "未开始";
    case "discovering":
      return "发现剧集中";
    case "downloading":
      return "下载中";
    case "paused":
      return "已暂停";
    case "ready":
      return "就绪";
    case "processing":
      return "处理中";
    case "review":
      return "待复核";
    case "completed":
      return "已导出";
    case "error":
      return "异常";
    default:
      return status;
  }
}

export function getDownloadStatusLabel(status: string) {
  switch (status) {
    case "pending":
      return "待下载";
    case "downloading":
      return "下载中";
    case "done":
      return "已下载";
    case "failed":
      return "下载失败";
    default:
      return status;
  }
}

export function getProcessStatusLabel(status: string) {
  switch (status) {
    case "pending":
      return "待处理";
    case "segmented":
      return "已切分";
    default:
      return status;
  }
}

export function getReviewStateLabel(status: string) {
  switch (status) {
    case "accepted":
      return "已采纳";
    case "needs_review":
      return "待复核";
    case "rejected":
      return "已拒绝";
    default:
      return status;
  }
}

export function getJobStatusLabel(status: string) {
  switch (status) {
    case "pending":
      return "排队中";
    case "running":
      return "执行中";
    case "succeeded":
      return "已完成";
    case "failed":
      return "失败";
    default:
      return status;
  }
}
