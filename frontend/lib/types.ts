export interface User {
  id: number;
  email: string;
  full_name: string;
  provider: string;
  is_active: boolean;
  created_at: string;
}

export interface Group {
  id: number;
  name: string;
  created_by_id: number;
  created_at: string;
}

export interface GroupListItem extends Group {
  is_member: boolean;
}

export interface Message {
  id: number;
  group_id: number;
  sender_id: number | null;
  content: string;
  message_type: "user" | "system";
  created_at: string;
}

export interface MessagePage {
  items: Message[];
  has_more: boolean;
}

export interface AccessTokenResponse {
  access_token: string;
  token_type: "bearer";
}

export interface RegisterInput {
  full_name: string;
  email: string;
  password: string;
}

export interface LoginInput {
  email: string;
  password: string;
}
