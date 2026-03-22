import { ChangeEvent, FormEvent } from "react";

import { useWorkspace } from "../../app/workspace";
import { SectionCard } from "../../components/SectionCard";

export function CharactersStagePage() {
  const {
    selectedProject,
    characters,
    characterForm,
    setCharacterForm,
    busy,
    createCharacter,
    uploadCharacterReference,
    stageSummaries,
  } = useWorkspace();

  async function handleCreateCharacter(event: FormEvent<HTMLFormElement>) {
    await createCharacter(event);
  }

  async function handleReferenceUpload(characterId: number, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    await uploadCharacterReference(characterId, file);
  }

  return (
    <div className="stage-page">
      <SectionCard title="角色声纹配置" subtitle="第一版继续以角色参考音频为中心，不强制引入 ASR 或文本对齐。">
        <div className="stage-page__headline-grid">
          <div className="hero-stat-card">
            <span>当前项目</span>
            <strong>{selectedProject?.name ?? "未选择项目"}</strong>
            <p>建议每个角色至少准备 1 段干净参考音频。</p>
          </div>
          <div className="hero-stat-card">
            <span>角色数量</span>
            <strong>{stageSummaries.characters.value}</strong>
            <p>{stageSummaries.characters.hint}</p>
          </div>
          <div className="hero-stat-card">
            <span>配置目标</span>
            <strong>多参考聚类</strong>
            <p>后续可继续追加参考音频，持续修正角色中心向量。</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="新增角色" subtitle="阈值继续保留在显眼位置，方便调节自动采纳和待复核边界。">
        <form className="character-form character-form--page" onSubmit={(event) => void handleCreateCharacter(event)}>
          <input
            placeholder="角色名称"
            value={characterForm.name}
            onChange={(event) => setCharacterForm((current) => ({ ...current, name: event.target.value }))}
          />
          <input
            placeholder="自动采纳阈值"
            value={characterForm.threshold_accept}
            onChange={(event) => setCharacterForm((current) => ({ ...current, threshold_accept: event.target.value }))}
          />
          <input
            placeholder="待复核阈值"
            value={characterForm.threshold_review}
            onChange={(event) => setCharacterForm((current) => ({ ...current, threshold_review: event.target.value }))}
          />
          <button disabled={busy || !selectedProject || !characterForm.name} type="submit">
            新建角色
          </button>
        </form>
      </SectionCard>

      <SectionCard title="角色列表" subtitle="每张卡聚合角色阈值、参考音频列表和追加上传入口。">
        <div className="card-grid">
          {characters.map((character) => (
            <article key={character.id} className="mini-card mini-card--tall">
              <div className="mini-card__title">{character.name}</div>
              <div className="mini-card__body">
                自动采纳 {character.threshold_accept} · 待复核 {character.threshold_review}
              </div>
              <div className="character-reference-list">
                {character.references.map((reference) => (
                  <div key={reference.id} className="character-reference-item">
                    <span>{reference.original_filename}</span>
                    <span>{reference.duration_seconds.toFixed(2)}s</span>
                  </div>
                ))}
                {character.references.length === 0 ? <span>还没有参考音频</span> : null}
              </div>
              <label className="file-button">
                上传参考音频
                <input accept=".wav,audio/*" type="file" onChange={(event) => void handleReferenceUpload(character.id, event)} />
              </label>
            </article>
          ))}
          {characters.length === 0 ? <div className="empty-note">先创建角色，再上传参考音频。</div> : null}
        </div>
      </SectionCard>
    </div>
  );
}
