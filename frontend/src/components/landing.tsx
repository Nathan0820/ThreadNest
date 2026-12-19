"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  Shuffle,
  Feather,
  Pencil,
  LockKeyhole,
  UsersRound,
  BookOpen,
  Plus,
  Moon,
  Sun,
  ArrowUpRight,
} from "lucide-react";
import { Brand } from "./brand";
import { Appearance } from "./appearance";
import { Landscape } from "./landscape";
import "./landing.css";

export const prompts = [
  "What made you smile today?",
  "What song is on repeat lately?",
  "What’s a small win worth sharing?",
  "Where do you go to clear your head?",
];

function WritingSample() {
  const [index, setIndex] = useState(0);
  const [text, setText] = useState("");
  const [preview, setPreview] = useState(false);
  return (
    <section className="sample" aria-label="Try writing a post">
      <div className="sample-heading">
        <Feather size={18} />
        <strong>{preview ? "Post preview" : "Try a writing prompt"}</strong>
        {!preview && (
          <button
            type="button"
            onClick={() => setIndex((index + 1) % prompts.length)}
          >
            <Shuffle size={15} /> New prompt
          </button>
        )}
      </div>
      <h2 aria-live="polite" id="prompt">
        <span key={index}>{prompts[index]}</span>
      </h2>
      {preview ? (
        <div className="sample-post">
          <span className="sample-avatar" aria-hidden="true">
            Y
          </span>
          <div>
            <div className="sample-byline">
              <strong>You</strong>
              <span>just now</span>
            </div>
            <p className="sample-output">{text}</p>
            <span className="sample-reach">
              <UsersRound size={13} aria-hidden="true" />
              Members
            </span>
          </div>
        </div>
      ) : (
        <textarea
          aria-labelledby="prompt"
          aria-describedby="sample-notice"
          placeholder="Start typing here…"
          rows={2}
          maxLength={280}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      )}
      <div className="sample-actions">
        <small id="sample-notice">
          Just a preview. Nothing is saved or posted.
        </small>
        <button disabled={!text.trim()} onClick={() => setPreview(!preview)}>
          {preview ? (
            <>
              Edit <Pencil size={14} />
            </>
          ) : (
            <>
              Preview <ArrowRight size={15} />
            </>
          )}
        </button>
      </div>
    </section>
  );
}

const steps = [
  {
    title: "Start with a private draft",
    description:
      "Jot down a few lines on the bus. Open Drafts on your laptop later and pick up where you left off.",
    icon: LockKeyhole,
    label: "Only you",
  },
  {
    title: "Share when you’re ready",
    description:
      "Publish to the members’ feed. You can edit your words, move the post back to Drafts, or delete it whenever you like.",
    icon: UsersRound,
    label: "Signed-in members",
  },
  {
    title: "Catch up at your own pace",
    description:
      "See the newest updates first. Open a post to read it in full or copy a link for a friend who’s on Threadnest.",
    icon: BookOpen,
    label: "Newest first",
  },
];

function Tour() {
  const [active, setActive] = useState(0);
  const track = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const { icon: Icon, label } = steps[active];

  useEffect(() => {
    const section = track.current!;
    const panel = stage.current!;
    const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
    let frame = 0;
    let previous = -1;

    function update() {
      frame = 0;
      const distance = section.offsetHeight - panel.offsetHeight;
      if (distance <= 0) return;
      const top = section.getBoundingClientRect().top;
      const progress = Math.min(1, Math.max(0, -top / distance));
      if (progress === previous) return;
      previous = progress;
      panel.style.setProperty("--progress", String(progress));
      setActive(Math.round(progress * (steps.length - 1)));
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    function measure() {
      // Keep the regular accordion when zoom or a short screen leaves too little room.
      section.toggleAttribute(
        "data-scroll",
        motion.matches && panel.scrollHeight <= window.innerHeight + 1,
      );
      previous = -1;
      schedule();
    }
    const resize = new ResizeObserver(measure);
    resize.observe(panel);
    measure();
    motion.addEventListener("change", measure);
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", measure);
    return () => {
      resize.disconnect();
      motion.removeEventListener("change", measure);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", measure);
      cancelAnimationFrame(frame);
    };
  }, []);

  function chooseStep(index: number) {
    const section = track.current!;
    const distance = section.offsetHeight - stage.current!.offsetHeight;
    if (distance > 0) {
      window.scrollBy({
        top:
          section.getBoundingClientRect().top +
          (distance * index) / (steps.length - 1),
        behavior: "smooth",
      });
    } else {
      setActive(index);
    }
  }
  return (
    <section
      ref={track}
      className="tour-track"
      id="tour"
      aria-labelledby="tour-title"
    >
      <div ref={stage} className="tour">
        <div>
          <h2 id="tour-title">
            From a passing thought <em>to a shared moment.</em>
          </h2>
          {steps.map(({ title, description }, i) => (
            <div key={title} className="tour-step">
              <button
                aria-expanded={i === active}
                aria-controls={"step-" + i}
                onClick={() => chooseStep(i)}
              >
                <span>0{i + 1}</span>
                {title}
                <ArrowRight size={18} />
              </button>
              <p id={"step-" + i} hidden={i !== active}>
                {description}
              </p>
            </div>
          ))}
        </div>
        <div className="tour-art" data-step={active}>
          <Landscape />
          <div key={active} className="paper">
            <Icon size={54} strokeWidth={1.4} aria-hidden="true" />
            <strong aria-live="polite">{label}</strong>
          </div>
          <div className="tour-progress" aria-hidden="true" />
        </div>
      </div>
    </section>
  );
}

const questions = [
  [
    "Who can read my posts?",
    "Anyone with a Threadnest account can sign in and read published posts. A shared link still requires sign-in. Only you can read your drafts.",
  ],
  [
    "Can I change my mind after publishing?",
    "Yes. Open the post menu to edit it, move it back to Drafts, or delete it. Moving it back hides it from other members, even if they have the link.",
  ],
  [
    "What can other members see about me?",
    "Your posts show your username and optional profile photo. Your email stays off your posts. Anyone with the direct image link can view your photo.",
  ],
  [
    "Does the writing prompt save my words?",
    "The preview stays on this page. Copy anything you want to keep before you leave. Once you sign in, use Save draft to keep writing across devices.",
  ],
];

export function Landing() {
  return (
    <main id="main-content" className="welcome">
      <div className="vista">
        <Landscape />
        <header>
          <Link href="/" aria-label="Threadnest home">
            <Brand />
          </Link>
          <nav aria-label="Visitor navigation">
            <Appearance />
            <Link href="/login">Sign in</Link>
            <Link className="join" href="/register">
              Sign up
            </Link>
          </nav>
        </header>
        <section className="pitch">
          <h1>
            <span>Little thoughts.</span>
            <em>Big connections.</em>
          </h1>
          <p>
            A quieter place to share everyday moments. Keep a private draft,
            publish a short post, or see what’s on someone else’s mind.
          </p>
          <div>
            <Link className="join" href="/register">
              Join Threadnest <ArrowRight size={18} />
            </Link>
            <a href="#tour">
              How it works <ArrowDown size={17} />
            </a>
          </div>
        </section>
        <WritingSample />
      </div>
      <Tour />
      <section className="reading">
        <div className="reading-icons" aria-hidden="true">
          <Sun />
          <Moon />
        </div>
        <h2>
          Morning coffee or <em>midnight thoughts?</em>
        </h2>
        <p>
          Choose a light page for a sunny window seat, switch to dark mode
          before bed, or let Threadnest follow your device. Try it here and this
          browser will remember your choice.
        </p>
        <Appearance label="Try a theme" />
      </section>
      <section className="questions">
        <h2>Before you join</h2>
        {questions.map(([question, answer]) => (
          <details key={question}>
            <summary>
              {question}
              <Plus size={19} aria-hidden="true" />
            </summary>
            <p>{answer}</p>
          </details>
        ))}
      </section>
      <section className="invitation">
        <h2>
          What’s on <em>your mind?</em>
        </h2>
        <p>Join the community and start your first draft.</p>
        <Link href="/register" className="join">
          Get started <ArrowUpRight size={18} />
        </Link>
      </section>
      <footer>
        <Brand />
        <Link href="/register">
          Create an account <ArrowRight size={16} />
        </Link>
      </footer>
    </main>
  );
}
