export type User = {
  id: number;
  username: string;
  picture_id?: string | null;
  email: string;
  created_at: string;
  is_operator?: boolean;
  email_verified?: boolean;
  is_private?: boolean;
};
export type Post = {
  id: number;
  author_id: number | null;
  author_picture_id?: string | null;
  author_username?: string | null;
  author_is_private?: boolean;
  title: string;
  content: string;
  published: boolean;
  created_at: string;
  like_count: number;
  liked_by_me: boolean;
  comment_count: number;
  comments_open: boolean;
  hidden?: boolean;
  photos?: Photo[];
};
// `url` is a 5-minute signed link: an API path, or a full URL with S3 storage (see photoSrc).
export type Photo = { id: string; width: number; height: number; url: string };
export type Comment = {
  id: number;
  post_id: number;
  author_id: number;
  author_username: string;
  author_picture_id?: string | null;
  content: string;
  created_at: string;
  updated_at: string | null;
};
export type CommentPage = { items: Comment[]; next_cursor: string | null };
export type Session = { user: User | null; unavailable: boolean };
export type FeedScope = "home" | "following" | "mine" | "drafts";
export type PostPage = { items: Post[]; next_cursor: string | null };
export type OwnerPostPage = PostPage & {
  published_total: number;
  draft_total: number;
};
// A row in the member's private history; post_title is null while the post is hidden from them.
export type HistoryItem = {
  post_id: number;
  post_title: string | null;
  created_at: string;
  id?: number;
  content?: string;
};
export type HistoryPage = { items: HistoryItem[]; next_cursor: string | null };
export type Profile = {
  username: string;
  picture_id: string | null;
  post_count: number;
  follower_count: number;
  following_count: number;
  followed_by_me: boolean;
  follows_me: boolean;
  is_private: boolean;
  // Your follow request is waiting for their approval.
  requested_by_me: boolean;
};
export type Connection = {
  username: string;
  picture_id: string | null;
  followed_by_me: boolean;
  follows_me: boolean;
};
export type ConnectionPage = {
  items: Connection[];
  next_cursor: string | null;
};
// One entry in your private Activity. post_title and comment_content are set for likes and comments.
export type ActivityItem = {
  id: number;
  kind: "follow" | "follow_request" | "like" | "comment";
  actor_username: string;
  actor_picture_id: string | null;
  followed_by_me: boolean;
  post_id: number | null;
  post_title: string | null;
  comment_content: string | null;
  created_at: string;
  read: boolean;
};
export type ActivityPage = {
  items: ActivityItem[];
  next_cursor: string | null;
};
export type ModerationItem = {
  id: number;
  action: "hide" | "unhide";
  reason: string;
  created_at: string;
  operator_username: string | null;
  post_id: number | null;
  post_title: string | null;
  post_author_username: string | null;
  post_hidden: boolean;
};
export type ModerationPage = {
  items: ModerationItem[];
  next_cursor: string | null;
};
