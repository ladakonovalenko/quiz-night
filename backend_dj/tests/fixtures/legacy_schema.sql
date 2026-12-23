-- Schema of the FastAPI version (tag fastapi-final), from `pg_dump --schema-only`.
-- Used by tests/test_import_legacy.py to prove the data import works.

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

CREATE TABLE public.answers (
    id integer NOT NULL,
    game_id integer NOT NULL,
    question_id integer NOT NULL,
    team_id integer NOT NULL,
    raw_text character varying(200) NOT NULL,
    normalized_text character varying(200) NOT NULL,
    submitted_at timestamp with time zone DEFAULT now() NOT NULL,
    is_correct boolean,
    points_awarded integer DEFAULT 0 NOT NULL,
    judged_at timestamp with time zone
);

CREATE SEQUENCE public.answers_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.answers_id_seq OWNED BY public.answers.id;

CREATE TABLE public.games (
    id integer NOT NULL,
    quiz_id integer NOT NULL,
    host_id integer NOT NULL,
    code character varying(6) NOT NULL,
    screen_token_hash character varying(64) NOT NULL,
    status character varying(16) DEFAULT 'lobby'::character varying NOT NULL,
    venue_name character varying(120),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    state_version integer DEFAULT 0 NOT NULL,
    phase character varying(20) DEFAULT 'lobby'::character varying NOT NULL,
    question_index integer DEFAULT '-1'::integer NOT NULL,
    question_started_at timestamp with time zone,
    question_ends_at timestamp with time zone,
    quiz_snapshot jsonb,
    groups jsonb DEFAULT '[]'::jsonb NOT NULL,
    leaderboard jsonb DEFAULT '[]'::jsonb NOT NULL,
    last_shown_scores jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_games_phase_valid CHECK (((phase)::text = ANY ((ARRAY['lobby'::character varying, 'question_active'::character varying, 'question_closed'::character varying, 'review'::character varying, 'answer_revealed'::character varying, 'leaderboard'::character varying, 'finished'::character varying])::text[]))),
    CONSTRAINT ck_games_status_valid CHECK (((status)::text = ANY ((ARRAY['lobby'::character varying, 'in_progress'::character varying, 'finished'::character varying])::text[])))
);

CREATE SEQUENCE public.games_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.games_id_seq OWNED BY public.games.id;

CREATE TABLE public.hosts (
    id integer NOT NULL,
    email character varying(254) NOT NULL,
    password_hash character varying(100) NOT NULL,
    display_name character varying(80) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.hosts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.hosts_id_seq OWNED BY public.hosts.id;

CREATE TABLE public.questions (
    id integer NOT NULL,
    round_id integer NOT NULL,
    "position" integer NOT NULL,
    text text NOT NULL,
    correct_answer character varying(200) NOT NULL,
    accepted_variants character varying(200)[] DEFAULT '{}'::character varying[] NOT NULL,
    answer_time_sec integer,
    points integer DEFAULT 1 NOT NULL,
    explanation text,
    CONSTRAINT ck_questions_answer_time_range CHECK (((answer_time_sec IS NULL) OR ((answer_time_sec >= 5) AND (answer_time_sec <= 600)))),
    CONSTRAINT ck_questions_points_range CHECK (((points >= 1) AND (points <= 10)))
);

CREATE SEQUENCE public.questions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.questions_id_seq OWNED BY public.questions.id;

CREATE TABLE public.quizzes (
    id integer NOT NULL,
    host_id integer NOT NULL,
    title character varying(120) NOT NULL,
    description text,
    default_answer_time_sec integer DEFAULT 60 NOT NULL,
    similarity_threshold integer DEFAULT 85 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_quizzes_answer_time_range CHECK (((default_answer_time_sec >= 5) AND (default_answer_time_sec <= 600))),
    CONSTRAINT ck_quizzes_similarity_range CHECK (((similarity_threshold >= 50) AND (similarity_threshold <= 100)))
);

CREATE SEQUENCE public.quizzes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.quizzes_id_seq OWNED BY public.quizzes.id;

CREATE TABLE public.rounds (
    id integer NOT NULL,
    quiz_id integer NOT NULL,
    "position" integer NOT NULL,
    title character varying(120) NOT NULL
);

CREATE SEQUENCE public.rounds_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.rounds_id_seq OWNED BY public.rounds.id;

CREATE TABLE public.teams (
    id integer NOT NULL,
    game_id integer NOT NULL,
    name character varying(40) NOT NULL,
    token_hash character varying(64) NOT NULL,
    joined_at timestamp with time zone DEFAULT now() NOT NULL,
    name_key character varying(200) NOT NULL
);

CREATE SEQUENCE public.teams_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.teams_id_seq OWNED BY public.teams.id;

ALTER TABLE ONLY public.answers ALTER COLUMN id SET DEFAULT nextval('public.answers_id_seq'::regclass);

ALTER TABLE ONLY public.games ALTER COLUMN id SET DEFAULT nextval('public.games_id_seq'::regclass);

ALTER TABLE ONLY public.hosts ALTER COLUMN id SET DEFAULT nextval('public.hosts_id_seq'::regclass);

ALTER TABLE ONLY public.questions ALTER COLUMN id SET DEFAULT nextval('public.questions_id_seq'::regclass);

ALTER TABLE ONLY public.quizzes ALTER COLUMN id SET DEFAULT nextval('public.quizzes_id_seq'::regclass);

ALTER TABLE ONLY public.rounds ALTER COLUMN id SET DEFAULT nextval('public.rounds_id_seq'::regclass);

ALTER TABLE ONLY public.teams ALTER COLUMN id SET DEFAULT nextval('public.teams_id_seq'::regclass);

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT pk_answers PRIMARY KEY (id);

ALTER TABLE ONLY public.games
    ADD CONSTRAINT pk_games PRIMARY KEY (id);

ALTER TABLE ONLY public.hosts
    ADD CONSTRAINT pk_hosts PRIMARY KEY (id);

ALTER TABLE ONLY public.questions
    ADD CONSTRAINT pk_questions PRIMARY KEY (id);

ALTER TABLE ONLY public.quizzes
    ADD CONSTRAINT pk_quizzes PRIMARY KEY (id);

ALTER TABLE ONLY public.rounds
    ADD CONSTRAINT pk_rounds PRIMARY KEY (id);

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT pk_teams PRIMARY KEY (id);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT uq_answers_game_question_team UNIQUE (game_id, question_id, team_id);

ALTER TABLE ONLY public.hosts
    ADD CONSTRAINT uq_hosts_email UNIQUE (email);

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT uq_teams_token_hash UNIQUE (token_hash);

CREATE INDEX ix_answers_question_id ON public.answers USING btree (question_id);

CREATE INDEX ix_answers_team_id ON public.answers USING btree (team_id);

CREATE INDEX ix_games_code ON public.games USING btree (code);

CREATE INDEX ix_games_host_id ON public.games USING btree (host_id);

CREATE INDEX ix_games_quiz_id ON public.games USING btree (quiz_id);

CREATE INDEX ix_questions_round_id ON public.questions USING btree (round_id);

CREATE INDEX ix_quizzes_host_id ON public.quizzes USING btree (host_id);

CREATE INDEX ix_rounds_quiz_id ON public.rounds USING btree (quiz_id);

CREATE UNIQUE INDEX uq_games_active_code ON public.games USING btree (code) WHERE ((status)::text <> 'finished'::text);

CREATE UNIQUE INDEX uq_teams_game_id_name_key ON public.teams USING btree (game_id, name_key);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT fk_answers_game_id_games FOREIGN KEY (game_id) REFERENCES public.games(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT fk_answers_question_id_questions FOREIGN KEY (question_id) REFERENCES public.questions(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT fk_answers_team_id_teams FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.games
    ADD CONSTRAINT fk_games_host_id_hosts FOREIGN KEY (host_id) REFERENCES public.hosts(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.games
    ADD CONSTRAINT fk_games_quiz_id_quizzes FOREIGN KEY (quiz_id) REFERENCES public.quizzes(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.questions
    ADD CONSTRAINT fk_questions_round_id_rounds FOREIGN KEY (round_id) REFERENCES public.rounds(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.quizzes
    ADD CONSTRAINT fk_quizzes_host_id_hosts FOREIGN KEY (host_id) REFERENCES public.hosts(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.rounds
    ADD CONSTRAINT fk_rounds_quiz_id_quizzes FOREIGN KEY (quiz_id) REFERENCES public.quizzes(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT fk_teams_game_id_games FOREIGN KEY (game_id) REFERENCES public.games(id) ON DELETE CASCADE;

