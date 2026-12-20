"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type CSSProperties } from "react";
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
  Ellipsis,
  Trash2,
  Undo2,
  Copy,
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
          <button type="button" onClick={() => setIndex(index + 1)}>
            <Shuffle size={15} /> New prompt
          </button>
        )}
      </div>
      <h2 aria-live="polite" id="prompt">
        {/* index counts up so only the very first prompt waits for the card to land */}
        <span key={index} data-first={index === 0 || undefined}>
          {prompts[index % prompts.length]}
        </span>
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

const promise =
  "No ranking. No public audience. No one chasing your attention. Just short posts from people you know, newest first.";

function Statement() {
  const words = promise.split(" ");
  return (
    <section
      className="statement-track"
      aria-labelledby="statement-title"
      style={{ "--n": words.length } as CSSProperties}
    >
      <div className="statement">
        <h2 id="statement-title">
          Less noise. <em>More conversation.</em>
        </h2>
        <p>
          {words.map((word, i) => (
            <span key={i} style={{ "--i": i } as CSSProperties}>
              {word}{" "}
            </span>
          ))}
        </p>
      </div>
    </section>
  );
}

const feed = [
  {
    name: "mira",
    title: "What did you build this week?",
    body: "A bookshelf from a flat-pack kit. One screw left over, which I’m calling a bonus.",
    time: "4m",
  },
  {
    name: "jun",
    title: "On repeat lately",
    body: "The same three songs on the walk to work. The walk is getting shorter, somehow.",
    time: "26m",
  },
  {
    name: "you",
    title: "Weekend plans",
    body: "Half an idea about the lake. I’ll finish this one later.",
    time: "1h",
    draft: true,
  },
  {
    name: "sol",
    title: "A small win",
    body: "Finally fixed the squeaky door. The whole flat sounds calmer.",
    time: "2h",
  },
  {
    name: "ana",
    title: "Clearing my head",
    body: "Early bus, front seat, no phone for ten whole minutes. Recommend.",
    time: "3h",
  },
];

function FeedShowcase() {
  return (
    <section className="feed-track" aria-labelledby="feed-title">
      <div className="feed-stage">
        <h2 id="feed-title">
          Everyone’s latest, <em>in one quiet feed.</em>
        </h2>
        <div
          className="device"
          role="img"
          aria-label="An example members’ feed"
        >
          <div className="device-bar" aria-hidden="true">
            <Brand />
          </div>
          <ul className="device-feed" aria-hidden="true">
            {feed.map((post) => (
              <li key={post.title}>
                <span className="sample-avatar">{post.name[0]}</span>
                <div>
                  <div className="sample-byline">
                    <strong>{post.name}</strong>
                    <span>{post.time}</span>
                  </div>
                  <strong>{post.title}</strong>
                  <p>{post.body}</p>
                  <span className="sample-reach">
                    {post.draft ? (
                      <LockKeyhole size={12} />
                    ) : (
                      <UsersRound size={12} />
                    )}
                    {post.draft ? "Only you" : "Members"}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <ul className="feed-notes">
          <li>Newest first. Nothing reordered.</li>
          <li>Your drafts show up only for you.</li>
          <li>Usernames on posts. Email addresses never.</li>
        </ul>
      </div>
    </section>
  );
}

function MiniPost({ draft = false }: { draft?: boolean }) {
  return (
    <div className="mini-post">
      <span className="sample-avatar">y</span>
      <div>
        <strong>Weekend plans</strong>
        <p>Half an idea about the lake…</p>
        <span className="sample-reach">
          {draft ? <LockKeyhole size={12} /> : <UsersRound size={12} />}
          {draft ? "Only you" : "Members"}
        </span>
      </div>
      <Ellipsis size={16} />
    </div>
  );
}

const controls = [
  {
    title: "Write now, share later.",
    text: "Every post starts as a private draft. Publish it when it feels right.",
    art: (
      <>
        <MiniPost draft />
        <span className="mini-button">Publish</span>
      </>
    ),
  },
  {
    title: "Edit whenever you like.",
    text: "Fix a typo or add a thought after it’s out. It’s still your post.",
    art: (
      <div className="mini-editor">
        <strong>Weekend plans</strong>
        <p>
          Half an idea about the lake. Maybe a picnic
          <i className="caret" />
        </p>
        <span className="mini-button">Save changes</span>
      </div>
    ),
  },
  {
    title: "Take it back to Drafts.",
    text: "Changed your mind? Members stop seeing it, even with the link.",
    art: (
      <>
        <MiniPost />
        <div className="mini-menu">
          <span>
            <Pencil size={13} /> Edit post
          </span>
          <span data-active>
            <Undo2 size={13} /> Move to drafts
          </span>
          <span>
            <Copy size={13} /> Copy link
          </span>
        </div>
      </>
    ),
  },
  {
    title: "Delete, with one check first.",
    text: "Nothing disappears by accident. We always ask before anything is gone.",
    art: (
      <div className="mini-dialog">
        <strong>Delete this post?</strong>
        <p>“Weekend plans” will be permanently deleted.</p>
        <div>
          <span>Keep post</span>
          <span className="mini-button">
            <Trash2 size={12} /> Delete post
          </span>
        </div>
      </div>
    ),
  },
];

function Controls() {
  return (
    <section className="yours-track" aria-labelledby="yours-title">
      <div className="yours">
        <h2 id="yours-title">
          Your words <em>stay yours.</em>
        </h2>
        <ol className="yours-rail">
          {controls.map(({ title, text, art }) => (
            <li key={title}>
              <div className="yours-art" aria-hidden="true">
                {art}
              </div>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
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
  const vista = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = vista.current!;
    // Pause the ambient loops while the hero is scrolled away.
    const observer = new IntersectionObserver(([entry]) =>
      element.toggleAttribute("data-still", !entry.isIntersecting),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return (
    <main id="main-content" className="welcome">
      <div ref={vista} className="vista">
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
      <Statement />
      <FeedShowcase />
      <Controls />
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
