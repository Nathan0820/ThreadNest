export type User = {
  id: number;
  username: string;
  picture_id?: string | null;
  email: string;
  created_at: string;
};
export type Post = {
  id: number;
  author_id: number | null;
  author_picture_id?: string | null;
  author_username?: string | null;
  title: string;
  content: string;
  published: boolean;
  created_at: string;
  like_count: number;
  liked_by_me: boolean;
};
export type Session = { user: User | null; unavailable: boolean };
export type FeedScope = "home" | "mine" | "drafts";
export type PostPage = { items: Post[]; next_cursor: string | null };
export type OwnerPostPage = PostPage & {
  published_total: number;
  draft_total: number;
};
