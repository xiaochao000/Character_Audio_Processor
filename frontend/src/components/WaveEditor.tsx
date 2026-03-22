import { useEffect, useMemo, useRef, useState } from "react";
import WaveSurfer from "wavesurfer.js";
import RegionsPlugin from "wavesurfer.js/dist/plugins/regions.esm.js";

type WaveEditorProps = {
  audioUrl: string;
  duration: number;
  onTrim: (startOffset: number, endOffset: number) => Promise<void>;
  onSplit: (splitOffset: number) => Promise<void>;
};

export function WaveEditor({ audioUrl, duration, onTrim, onSplit }: WaveEditorProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const waveSurferRef = useRef<WaveSurfer | null>(null);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(duration);
  const [cursor, setCursor] = useState(duration / 2 || 0);
  const regionColor = useMemo(() => "rgba(49, 90, 255, 0.20)", []);

  useEffect(() => {
    if (!containerRef.current || !audioUrl) {
      return;
    }

    const waveSurfer = WaveSurfer.create({
      container: containerRef.current,
      waveColor: "#8da2fb",
      progressColor: "#1b42ff",
      cursorColor: "#111827",
      height: 120,
      url: audioUrl,
    });
    const regions = waveSurfer.registerPlugin(RegionsPlugin.create());

    waveSurfer.on("ready", () => {
      const total = waveSurfer.getDuration();
      setStart(0);
      setEnd(total);
      setCursor(total / 2 || 0);
      const region = regions.addRegion({
        start: 0,
        end: total,
        drag: true,
        resize: true,
        color: regionColor,
      });
      region.on("update-end", () => {
        setStart(region.start);
        setEnd(region.end);
      });
    });

    waveSurfer.on("timeupdate", (currentTime) => {
      setCursor(currentTime);
    });

    waveSurferRef.current = waveSurfer;
    return () => {
      waveSurfer.destroy();
      waveSurferRef.current = null;
    };
  }, [audioUrl, regionColor]);

  const togglePlay = () => {
    waveSurferRef.current?.playPause();
  };

  return (
    <div className="wave-editor">
      <div ref={containerRef} />
      <div className="wave-editor__controls">
        <button onClick={togglePlay} type="button">
          播放 / 暂停
        </button>
        <span>起点 {start.toFixed(2)}s</span>
        <span>终点 {end.toFixed(2)}s</span>
        <span>游标 {cursor.toFixed(2)}s</span>
      </div>
      <div className="wave-editor__controls">
        <button onClick={() => void onTrim(start, end)} type="button">
          保存裁边
        </button>
        <button onClick={() => void onSplit(cursor)} type="button">
          按游标切开
        </button>
        <span>当前片段 {duration.toFixed(2)}s</span>
      </div>
    </div>
  );
}
