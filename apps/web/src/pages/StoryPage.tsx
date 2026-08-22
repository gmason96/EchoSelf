import { api } from "@continuity/api";
import { audioTimestamp } from "@continuity/core";
import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { Link, useParams } from "react-router-dom";

type Seg = { start_s: number; end_s: number; speaker: string; text: string;
             redacted?: boolean };

/* The story page — a book page that plays. Clicking a paragraph seeks the
   audio to that moment (text↔audio sync is the product's page-turn). */
export default function StoryPage() {
  const { id = "" } = useParams();
  const audioRef = useRef<HTMLAudioElement>(null);
  const stories = useQuery({ queryKey: ["stories"], queryFn: api.stories });
  const transcript = useQuery({
    queryKey: ["transcript", id],
    queryFn: () => api.storyTranscript(id),
    retry: 0,
  });
  const story = stories.data?.stories.find((s) => s.id === id);
  const span = (story?.span ?? {}) as { start_s?: number; end_s?: number };

  const segs = ((transcript.data?.segments ?? []) as Seg[]).filter(
    (s) => span.start_s === undefined ||
      (s.end_s >= (span.start_s ?? 0) - 0.5 && s.start_s <= (span.end_s ?? 1e9) + 0.5));

  return (
    <div className="wrap" style={{ paddingBottom: 60 }}>
      <header style={{ padding: "28px 0" }}>
        <Link to="/archive" className="soft small">← the archive</Link>
      </header>
      {story && (
        <>
          <h1 style={{ fontSize: "var(--fs-h1)" }}>{story.title}</h1>
          <p className="consent-badge" style={{ marginTop: 8 }}>
            Recorded with permission, asked for on the call.
          </p>
          <audio ref={audioRef} controls preload="none"
                 src={api.storyAudioUrl(story.id)} />
        </>
      )}
      {transcript.isError && (
        <p className="notice">Transcripts need “read” access — ask whoever
        invited you to widen your share if you'd like them.</p>
      )}
      <div className="transcript" style={{ fontSize: "var(--fs-body-lg)" }}>
        {segs.map((s, i) => (
          <p key={i}
             className={s.redacted ? "redacted"
               : s.speaker === "interviewer" ? "interviewer" : undefined}
             title={audioTimestamp(s.start_s)}
             onClick={() => {
               if (audioRef.current) {
                 audioRef.current.currentTime = Math.max(0, s.start_s);
                 audioRef.current.play();
               }
             }}>
            {s.text}
          </p>
        ))}
      </div>
    </div>
  );
}
