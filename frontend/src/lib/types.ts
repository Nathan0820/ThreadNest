export type User = {
  id: number;
  username: string;
  email: string;
  created_at: string;
};
export type Post = {
  id: number;
  author_id: number | null;
  author_username?: string | null;
  title: string;
  content: string;
  published: boolean;
  created_at: string;
};
export type Session = { user: User | null; unavailable: boolean };
export type FeedScope = "home" | "mine" | "drafts";
