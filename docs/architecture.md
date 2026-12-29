# Smart Health Intelligence Platform

# Architecture Design

## 1. Overview

本ドキュメントは、`Python-Smart-Health-Intelligence-Platform` のシステムアーキテクチャ、責務分離、データフロー、永続化、AI/ML連携、認証、マルチユーザー設計に関する基本方針を定義する。

本システムは、ユーザーの健康データを継続的に蓄積し、Feature Engineering、Analysis、Recommendation、AI、MLを段階的に組み合わせる健康管理プラットフォームである。ルールベースおよびAI/MLを利用して健康改善提案やレシピ生成を行うWebアプリケーションを目指す。

基本的な処理フロー：

```mermaid
flowchart TD
    A[Health Data] --> B[Persistence]
    B --> C[Feature Engineering]
    C --> D[Analysis]
    D --> E[Health Score]
    E --> F[Rule-based Recommendation]
    F --> G[AI / ML]
    G --> H[Recommendation]
```

---

## 2. System Goals

本システムの主な目的は以下とする。

* 健康データを継続的に記録できる
* 食事・運動・睡眠・体重などを統合的に管理できる
* 記録データから特徴量を生成できる
* 健康状態を分析・スコアリングできる
* ルールベースで改善提案を生成できる
* Gemini等のAIを利用してレシピを生成できる
* 将来的にMLによる予測・推薦を導入できる
* 複数ユーザーが安全に利用できる
* PostgreSQLを利用してデータを永続化できる
* Streamlit Community Cloud上で公開可能な構成とする
* テスト・Lint・型チェックを自動化する

---

## 3. Technology Stack

### 3.1 Application

* Python 3.13+
* Streamlit
* Pydantic

### 3.2 Database

* PostgreSQL
* SQLAlchemy
* Alembic
* psycopg3

PostgreSQLのホスティングサービスにはNeon(サーバーレスPostgreSQL)を採用した。標準のPostgreSQL接続文字列で接続するため、Neon固有の機能には依存しない(7.1節)。Neonはアイドル時に自動停止(scale-to-zero)するため、切断済みコネクションは`pool_pre_ping`で検知して再接続する(`database/connection.py`)。

### 3.3 AI

* Google Gemini API
* `google-genai`
* Pydantic Structured Output
* `scipy`(分析エージェントの統計処理)

### 3.4 ML

* LightGBM(モデル)
* MLflow(実験管理)

評価指標(MAE)・交差検証(forward-chaining)は外部ライブラリに頼らず`ml/metrics.py`・`ml/cross_validation.py`で実装している。

### 3.5 Development

* uv
* Ruff
* mypy
* pytest / pytest-cov
* GitHub Actions

---

## 4. Architecture Principles

以下を基本設計方針とする。

1. DomainとInfrastructureを分離する
2. Service層にユースケースおよびアプリケーションレベルのビジネスロジックを集約する
3. Repository Patternによって永続化処理を抽象化する
4. 外部サービスへの依存をInterface / Protocolによって抽象化する
5. ユーザー所有データを`user_id`によって分離する
6. Session Stateを永続データの保存場所として利用しない
7. Rule-based RecommendationをBaselineとして維持する
8. MLはRule-based Baselineとの比較によって採用判断する
9. MLを採用する場合でもRule-basedをFallbackとして保持する
10. PostgreSQLの具体的なクラウドサービスにアプリケーション層を直接依存させない
11. 複数Repositoryにまたがる更新処理はUnit of Workによって1トランザクションとして管理する
12. Domain ModelとDatabase ORM Modelを分離する
13. Database固有の情報をDomain Modelへ漏洩させない
14. ML Pipelineはまず1領域で確立し、その後必要に応じて他領域へ横展開する

---

## 5. High-Level Architecture

```mermaid
flowchart TD
    UI["<b>Streamlit UI</b><br/>Login / Dashboard / Today / Ask AI / Goals<br/>AI Recipes / CSV Import"]
    Service["<b>Service Layer</b><br/>User / Health / Meal / Workout / Sleep / Weight / Learning<br/>Goal / Task / DailyJournal / Recipe / Recommendation"]
    Domain["<b>Domain Layer</b><br/>Domain Models<br/>Business Rules"]
    AIML["<b>AI / ML Layer</b><br/>Gemini Provider<br/>FakeAIProvider<br/>Insight Agent<br/>ML Pipeline"]
    Repo["<b>Repository / Unit of Work</b><br/>Repository Pattern<br/>Transaction Management (UoW)"]
    DB[("<b>PostgreSQL</b><br/>Users / Health Logs / Meals / Recipes etc")]

    UI --> Service
    Service --> Domain
    Service --> AIML
    Domain --> Repo
    AIML --> Repo
    Repo --> DB
```

Domain LayerとAI/ML Layerはいずれも永続化が必要な場合、Repository / Unit of Workを経由してPostgreSQLへアクセスする。AI/ML Layer自体はDomain Modelを利用してデータをやり取りし、SQLAlchemyやPostgreSQLへ直接依存しない。

---

## 6. Layer Responsibilities

### 6.1 Presentation Layer

対象：

```text
app/
├── streamlit_app.py
├── views/
└── components/
```

責務：ユーザーインターフェース、ユーザー入力の受付、Service呼び出し、結果の表示、Streamlit Session State管理。

基本的な依存関係：

```mermaid
flowchart LR
    UI[UI] --> Service[Service]
```

`UI → Repository` のような直接依存は原則として避ける。

### 6.2 Service Layer

想定Service：

```text
services/
├── user_service.py
├── health_service.py
├── meal_service.py
├── workout_service.py
├── sleep_service.py
├── weight_service.py
├── learning_service.py
├── goal_service.py
├── task_service.py
├── daily_journal_service.py    # DailyPlanItem / DailyTaskLogの操作も含む
├── recommendation_service.py
└── recipe_service.py
```

責務：Domain Modelの操作、Repositoryの呼び出し、複数Repositoryを跨ぐ処理、Transaction境界の調整、Recommendation処理、AI Providerの呼び出し、Feature / Analysisの実行。

`GoalService`/`TaskService`/`DailyJournalService`はGoal/Task/DailyPlanItem/DailyTaskLog/DailyJournal(Daily Journal機能。requirements.md 4.4節・4.5節参照)を扱う。このデータはHealth Score/MLの入力にはしないため、Feature Engineering/Analysis層とは接続しない。

Serviceは具体的なPostgreSQL実装へ直接依存しない。

### 6.3 Domain Layer

対象：`src/health_intelligence/domain/`

主なDomain Model：

```text
User / HealthLog / MealLog / WorkoutLog / SleepLog
WeightLog / LearningLog / Ingredient / Recipe / RecipeIngredient
Goal / Task / DailyPlanItem / DailyTaskLog / DailyJournal
```

データベース固有の仕様やStreamlit固有の処理を持たせない。

`Locale`(UI表示言語、`domain/enums.py`)は`User.locale`として永続化するEnumで、i18n(6.6節)が参照する。

### 6.4 Pydanticとdataclassの使い分け

**dataclass** — Domain Model、Feature、Analysis Result、Recommendation Result、内部処理用データ構造。Domainを外部ライブラリから独立させ、内部モデルと外部入力を分離するため。

**Pydantic** — API Input/Output、AI Structured Output、RecipeInput、Configuration、外部入力Validation、AI Response Validation。

基本境界：

```mermaid
flowchart LR
    A[External Input] --> B[Pydantic]
    B --> C[Domain dataclass]
    C --> D[Service]
```

### 6.5 Repository Layer

対象：

```text
repositories/
├── user_repository.py
├── health_log_repository.py
├── meal_log_repository.py
├── workout_log_repository.py
├── sleep_log_repository.py
├── weight_log_repository.py
├── learning_log_repository.py
├── ingredient_repository.py
├── recipe_repository.py
├── recipe_ingredient_repository.py
├── goal_repository.py
├── task_repository.py
├── daily_plan_item_repository.py
├── daily_task_log_repository.py
└── daily_journal_repository.py
```

責務：CRUD、Query、Persistence、Database Exceptionの適切な変換、Unit of Workが提供するSessionの利用。

Repositoryはビジネスルールを持たない。「条件付きでMealLogを取得する」はRepositoryの責務、「Proteinが不足しているので改善提案を生成する」はService / Analysis / Recommendationの責務。

### 6.6 i18n (多言語対応)

対象：`app/i18n.py`

翻訳キーには日本語原文をそのまま使う(意味付きキーは導入しない)。`t(text, **kwargs)`が現在の表示言語に応じて`TRANSLATIONS`辞書を引き、無ければ原文をそのままフォールバック返却する。表示言語(`Locale`)は`User.locale`にDB永続化し、ログイン時にSession State(`AuthSessionState`)へコピーする。切り替えUIは`app/auth_guard.py`の「設定」(ページ右上のポップオーバー)に置く。

新規User作成時の初期表示言語は、ブラウザの`Accept-Language`(`st.context.locale`)から`detect_browser_locale()`で判定し、`UserService.get_or_create_user(default_locale=...)`へ渡す。既存Userの場合はDBに保存済みの本人の選択が常に優先される。ログイン画面には言語切り替えを置かない(`st.login()`はOAuthプロバイダ経由のリダイレクトを伴い、戻った時点でSession Stateがリセットされるため、ログイン前の選択をログイン後へ引き継げない)。そのためログイン画面の文言は常に英語固定とする。

```mermaid
flowchart LR
    Browser[Accept-Language] -. 新規User作成時のみ .-> DB
    DB[(User.locale)] --> Login[Login]
    Login --> Session[AuthSessionState.locale]
    Session --> T["t(text)"]
    T --> UI[Streamlit UI]
```

### 6.7 見た目の構成(テーマと24時間の帯)

配色は「夜から朝へ」。ページの背景は夜の色、入力欄・グラフ・表は明るい面に載せる。

* **基本の配色とフォント**: `.streamlit/config.toml`(グラフの系列色も含む)。フォントは`app/static/`から配信し、外部には取りに行かない。
* **テーマで表せない部分**: `app/components/theme.py`のCSS。ルーターが全ページの描画前に1回適用する。文字色は面ごとのCSS変数(`--fg`など)で切り替えるため、明るい面を増やすときは変数を定義するセレクタに加える。CSSはStreamlitの`data-testid`と`st-key-*`に依存するので、Streamlitを更新したら全ページの表示を確認する。
* **24時間の帯**: `app/components/day_band.py`。前半が位置の計算(純粋関数)、後半がHTMLの生成。
* **ログイン画面**: `app/components/login_sky.py`。帯と同じ時間の並びを半円に曲げた背景で、置いてあるのは見本の1日(ユーザーの記録ではない)。

帯の時間の決まりは次のとおり。

* 日付Xの行は、日本時間の「X-1日 18:00 〜 X日 18:00」(終了を含まない)。夜の食事とそのあとの睡眠を同じ行に並べるため。
* 睡眠は起床した日の行に入れる。行の範囲から出る部分は切るが、表示する時間と合計は記録のまま。
* 食事と運動は時刻で行を決めるため、18時以降のものは翌日の行に入る。「今日」ページではこれを「今夜」の行として2行目に出す。
* 筋トレは所要時間の記録が無いので、長さを持たない印にする。1日の睡眠が合計6時間未満の行は色を変える。

---

## 7. Database Architecture

### 7.1 Database / ORM / Migration

* PostgreSQL(本番はNeonを採用。標準の接続文字列のみを使い、特定クラウドサービスに直接依存しない)
* SQLAlchemyを利用。Domain ModelとORM Modelは分離する
* MigrationはAlembicを利用し、GitでMigrationファイルを管理する

### 7.2 Cloud Architecture

```mermaid
flowchart LR
    User[User Browser] --> Streamlit[Streamlit Community Cloud]
    Streamlit --> App[Application]
    App --> DB[(External PostgreSQL)]
```

永続データはStreamlit Community Cloudのローカルファイルシステムではなく、外部PostgreSQLへ保存する。

### 7.3 Database Connection / Environment Configuration

Database接続情報は環境変数またはStreamlit Secretsから取得する(ローカル: `.env`、本番: Streamlit Secrets)。`DATABASE_URL` をソースコードへ直接記述しない。

秘密情報(`DATABASE_URL`、`GEMINI_API_KEY` 等)はGit Repositoryへコミットしない。

### 7.4 リモートDB前提の性能設計

DBはリモート(Neon、アプリ実行環境からの往復は約110ms)のため、1回のService呼び出し(接続確認 + BEGIN + クエリ + ROLLBACK)に約360msかかる。一方Streamlitはウィジェット操作のたびにページ全体を再実行するため、DB往復の回数そのものを減らすことを性能設計の中心に置く。

* **読み取りキャッシュ**(`app/services.py`): 各Serviceを`_CachedService`で包み、読み取り系メソッド(`list_`/`get_`/`compute_`で始まるもの)の結果を引数ごとにプロセス内でキャッシュする(TTL 10分)。書き込み系メソッドが呼ばれたら、そのServiceと、同じテーブルを読む関連Service(`_DEPENDENTS`。例: 食事/睡眠/体重/運動 → `RecommendationService`、Goal/Task/DailyJournalは相互)のキャッシュを破棄する。読み込み中に書き込みがあった場合は古い値を保存しない(世代番号で判定)。アプリを経由しないDB変更はTTL経過まで反映されない。
* **並列プリフェッチ**(`prefetch()`): ページ冒頭の互いに独立した読み取りをスレッドプールで並列実行し、キャッシュが空の初回表示・書き込み直後の再描画でDB往復が直列に積み上がるのを防ぐ。ワーカースレッドには呼び出し元の`ScriptRunContext`を引き継ぐ。
* **一括書き込み**: CSVインポートは`record_*_logs(list)`で全件を1トランザクション・1回のcommitで保存する(1件ずつcommitすると件数×DB往復になる)。
* **N+1の回避**: 一覧取得で関連データを1件ずつ引かない(運動ログの種目・セットは`selectinload`、ダッシュボードのTask実績は期間一括取得、レシピの材料名・Goal進捗のTask実績は`IN`句で一括取得)。

---

## 8. user_id Architecture

### 8.1 基本方針

ユーザー所有データ(`HealthLog` / `MealLog` / `WorkoutLog` / `SleepLog` / `WeightLog` / `LearningLog` / `Recipe` / `Goal` / `Task` / `DailyPlanItem` / `DailyTaskLog` / `DailyJournal`)には原則として`user_id`を必須とする。

```mermaid
flowchart TD
    User[User]
    User --> HealthLog
    User --> MealLog
    User --> WorkoutLog
    User --> SleepLog
    User --> WeightLog
    User --> LearningLog
    User --> Recipe
    User --> Goal
    User --> Task
    User --> DailyPlanItem
    User --> DailyTaskLog
    User --> DailyJournal
```

### 8.2 共通データ

`Ingredient` 等のシステム共通データは原則として`user_id`を持たない。

### 8.3 Repository Boundary

`get_meal_logs(user_id)` のようにユーザーコンテキストを明示し、ユーザーAからユーザーBのデータへアクセスできない構造を基本とする。

### 8.4 user_id Exception Rules

内部処理・バッチ処理などユーザーコンテキストを必要としない処理では`user_id`を使用しない場合があるが、その場合はSystem Contextとして明示する。ユーザー所有データを処理するBatchでは、原則として対象ユーザーを明示する。**「user_idがない場合は全ユーザーを対象とする」という暗黙的な仕様は採用しない。**

---

## 9. Session State Architecture

主な状態：`authenticated` / `user_id` / `locale`(表示言語。ログイン時に`User.locale`から復元。6.6節参照。必要に応じてUI状態等を保持)。Session Stateを永続データ保存場所として利用しない。

```mermaid
flowchart LR
    Session[Session State] --> UserID[user_id]
    UserID --> Service
    Service --> Repository
    Repository --> DB[(PostgreSQL)]
```

### 9.1 Session Lifecycle

```mermaid
flowchart LR
    A[Application Start] --> B[Session Initialization]
    B --> C[Authentication]
    C --> D[Authenticated User]
    D --> E[user_id]
    E --> F[Application Usage]
    F --> G[Logout]
    G --> H[Session State Reset]
```

Logout時には、認証情報およびユーザー固有のSession Stateを適切にリセットする。

---

## 10. AI Architecture

AIサービスはProvider Patternによって抽象化する。

```mermaid
classDiagram
    class AIProvider {
        <<Protocol>>
    }
    class GeminiProvider
    class FakeAIProvider

    AIProvider <|.. GeminiProvider
    AIProvider <|.. FakeAIProvider
```

Service Layerは具体的なGemini APIに直接依存しない。

### 10.1 FakeAIProvider

API Key不要のテスト、APIコスト削減、API障害時のテスト、Deterministicなテスト、CIでのAI処理テストを目的とする。

### 10.2 AI Error Handling

Timeout / 429 Rate Limit / 503 Service Unavailable / Validation Error / その他API Errorを想定。429・503はRetry対象とし、指数バックオフを利用する。Timeoutを設定し無期限に待機しない。Validation ErrorはSchema Validationで検出する。

#### 10.2.1 Retry / Timeout方針(数値)

| 項目 | 値 |
| --- | --- |
| 最大試行回数 | 3回(初回+リトライ2回) |
| バックオフ基準秒数 | 1秒 |
| バックオフ倍率 | 2倍(指数) |
| Jitter | ±20% |
| 1回あたりのTimeout | 60秒 |
| 最悪ケース総待ち時間 | 約183秒(3回×60秒 + 1秒 + 2秒) |
| Retry対象 | 429 Rate Limit、503 Service Unavailableのみ |
| Retry対象外(即座に失敗) | Timeout、Validation Error、その他の4xxエラー |

`ai/retry_policy.py` の `RetryPolicy` / `DEFAULT_RETRY_POLICY` として定数化済みで、`GeminiProvider`はこれに従ってRetryループを実装している(google-genai SDK組み込みのRetryは無効化)。Timeoutは当初20秒としていたが、Gemini API連携の実装時に60秒へ変更した。最悪ケースの待ち時間が長いため、Streamlit UI側では生成中である旨をスピナーで表示し、最終的に失敗した場合はエラーメッセージを表示する。

### 10.3 分析エージェント(AIに質問)

`insight_agent/`に閉じ込めた、記録についての質問に答えるエージェント。`AIProvider`(レシピ・栄養推定用)とは別に、ツール呼び出しに対応した`LLMProvider` Protocol(`GeminiProvider` / `RuleBasedFakeLLM`)を持つ。例外と`RetryPolicy`は`ai/`のものを共用する。

別プロジェクト`Python-Health-Insight-Agent`の分析エージェントを、本システムへ統合したもの。型付きツール、統計処理、LLMとの対話ループを移し、データの取得は本システムのRepository / Unit of Workに置き換えた。振り返りメモの検索(RAG)は、索引をDBに置く形に作り直して統合した。SQLによる質問と独自の予測モデルは統合していない。

```mermaid
flowchart LR
    UI["views/insight.py"] -->|"user_id, 質問"| Loop["loop.py"]
    Loop <-->|"質問・ツール結果"| LLM[LLMProvider]
    Loop -->|"user_id, 引数"| Tools[ToolRegistry]
    Tools --> Data[InsightDataService]
    Tools --> Rec[RecommendationService]
    Tools --> Notes[NoteSearchService]
    Notes <-->|"検索語"| Embed[EmbeddingProvider]
    Data --> UoW["Unit of Work (READ ONLY)"]
    Rec --> UoW
    Notes --> UoW
```

* **ユーザー分離**: `user_id`はツールの引数に含めない。引数モデルは未知の項目を拒否するため、LLMが`user_id`を渡しても実行されない。エージェントは全ユーザーで共有し、`user_id`や会話を保持しない。
* **読み取り専用**: `build_uow_factory(read_only=True)`により、トランザクションを`SET TRANSACTION READ ONLY`で開始する。
* **判定はコードが行う**: 統計(`services/stats.py`)と所見(`services/findings.py`)は決定的に計算する。グラフもツールの戻り値から作り、LLMには渡さない。
* **期間取得**: 期間を指定するツールは`list_between`(半開区間)で必要な分だけ読む。睡眠は起床日に属し、前日の食事・運動と対応づける(`services/metrics.py`)。
* **上限**: ツール呼び出しは1問8回まで。超えた場合は、ツール無しで1回だけ回答させる。Timeoutは1回40秒(`factory.py`)。20秒では、混雑時に30秒前後かかる応答が失敗したため延ばした。1日の利用上限に達したときは再試行せず、上限が戻る時刻を伝える。
* **キャッシュ**: `get_insight_agent()`は`_CachedService`で包まない(`ask`が書き込みとみなされ、キャッシュが破棄されるため)。
* **会話**: `insight_chat:<user_id>`キーでSession Stateにだけ保存し、`AuthSessionState.logout()`で削除する。
* **ログ**: トークン数・ツール名・所要時間だけを記録し、質問の本文は残さない。

#### メモの検索(RAG)

`search_notes`ツールが、振り返り・明日変えること(`daily_journals`)と体調のメモ(`health_logs`)を意味の近さで検索する。

* **保存側で索引を作る**: `DailyJournalService`と`HealthService`が、保存の確定後に`NoteIndexService.sync`を呼ぶ。本文が変わったメモだけを`EmbeddingProvider`(`ai/embeddings.py`)に送る。失敗してもメモの保存は成功のままで、`services/backfill_note_embeddings.py`で作り直せる。
* **検索側は読むだけ**: 質問の処理中は、検索語の埋め込みと読み取りだけを行う。
* **`note_embeddings`テーブル**: ベクトル(pgvector、768次元)、本文のハッシュ、モデル名を持つ。本文と日付は持たず、検索時に元の記録と結合する。ハッシュが今の本文と違う行は検索に出ない。元の記録を消すと外部キーで一緒に消える。
* **順位と足切り**: 1ユーザーのメモは多くても数千件のため、近似インデックスは使わず、`user_id`で絞った全件とのコサイン類似度を計算する。モデルごとの下限(`min_similarity`)に満たないメモは返さない。Geminiの下限0.7は架空のメモでの実測による(`ai/measure_note_similarity.py`)。
* **検索は話題ごとに1回**: 意味で探すため、言い換えての再検索はしないようプロンプトとツールの説明で指示する(無料枠の利用回数を節約するため)。
* **該当なしの区別**: メモが無い、まだ検索できない、関連するメモが無い、を`status`で返し分ける。
* **メモ内の指示**: メモの本文はデータとして扱い、中の指示に従わないようプロンプトとツール結果の両方で伝える。従ってしまった場合でも、ツールは読み取り専用で、本人の記録しか読めない。
* **`AI_PROVIDER=fake`**: 文字の重なりで類似度を出す`HashingEmbeddingProvider`を使い、APIを呼ばない。

---

## 11. Recommendation & ML Architecture

### 11.1 Recommendation Architecture

```mermaid
flowchart LR
    Features --> Analysis
    Analysis --> Engine[Recommendation Engine]
    Engine --> RuleBased[Rule-based]
    Engine --> ML
```

Rule-based Recommendationは初期Recommendation Engineとして実装し、同時にML評価時のBaseline、MLが利用できない場合のFallbackとしても利用する。

> `RecommendationService`はDIコンテナ(`app/services.py`)に登録されている。Health Scoreはダッシュボードに表示し、改善提案は「AIに質問」のツールとしてのみ使う。

### 11.2 ML Architecture

```mermaid
flowchart LR
    HD[Health Data] --> DS[Dataset]
    DS --> DQC[Data Quality Check]
    DQC --> FDS[Feature Dataset]
    FDS --> BL[Baseline]
    FDS --> LGBM[LightGBM]
    LGBM --> TR[Training]
    TR --> EV[Evaluation]
    EV --> PR[Prediction]
    PR --> MLflow
```

### 11.3 ML Pipeline Development Strategy

全領域(Nutrition / Weight / Sleep / Workout)を同時に完成させるのではなく、まず1領域でPipeline全体を確立する。

```mermaid
flowchart LR
    S1[1領域を選択] --> S2[Dataset]
    S2 --> S3[Feature Dataset]
    S3 --> S4[Rule-based Baseline]
    S4 --> S5[LightGBM]
    S5 --> S6[Training]
    S6 --> S7[Evaluation]
    S7 --> S8[MLflow Tracking]
    S8 --> S9[採用判断]
    S9 --> S10[他領域へ横展開]
```

対象領域はPhase 8開始時点で、データ量・欠損率・Featureの品質・目的変数の定義可能性・予測可能性・Rule-based Baselineの性能・ML導入によるメリットを評価して決定する。

現状の対象はWeight領域(`ml/run_weight_pipeline.py`)。実行時にまず`ml/real_data.py`でDBの実データから`DailyFeatures`を組み立て、データ量・欠損率の基準(11.5.1)を確認する。基準を満たせば実データで評価して採用判断を`ml_artifacts/`へ保存し、満たさなければ60日到達の見込み日を表示した上で、ダミーデータによる配線確認のみを行う(ダミーデータの評価結果はMLflowへ記録するが、採用判断としては保存しない)。この判定はGitHub Actionsの定期ワークフロー(`ml-weight-readiness.yml`、毎週月曜06:00 JST)で継続的に実行する。

### 11.4 MLflow

Parameters / Metrics / Model / Experiment / Evaluation Resultsを記録し、実験の再現性・モデル比較・Baseline比較・採用判断に利用する。

### 11.5 ML Recommendation Strategy

* **ML採用**: MLがRule-based Baselineを十分に上回る場合
* **ML限定採用**: 領域ごとにMLの採否を判断(例: Nutrition→ML、Sleep→Rule)。すべての領域でMLを採用する必要はない
* **ML見送り**: MLがBaselineを上回らない場合はRule-basedを継続利用。ML Pipeline自体は構築・評価するが、製品Recommendationへの統合は見送ることができる

#### 11.5.1 判断基準(数値)

Nutrition/Weight/Sleep/Workoutの各領域ごとに、以下の基準で独立して判定する(詳細はrequirements.md 9.3.1)。

| 項目 | 基準 |
| --- | --- |
| 評価指標 | 回帰: MAE、分類: F1スコア。Weight領域は回帰(目的変数: 翌日の体重 − 当日の体重)のためMAE |
| 改善率閾値 | Baseline比で相対10%以上の改善 |
| 過学習チェック | train/validation誤差の差が相対20%以内 |
| 最低データ量 | 60日分以上のログ、欠損率30%未満 |
| 評価方法 | forward-chaining(時系列考慮)K分割交差検証 |

データ量・欠損率の基準を満たさない領域は、評価を待たずに見送り(Rule-based継続)とする。

### 11.6 ML Fallback

MLを製品Recommendationへ統合する場合でも、Rule-based RecommendationをFallbackとして保持する。

Fallback条件：MLモデルが利用できない / ML推論エラー / 性能が基準未達 / データ不足 / モデル更新中 / 特定領域ではML非採用。

```mermaid
flowchart TD
    Rec[Recommendation] --> Strategy{ML Strategy Check}
    Strategy -->|OK| ML[ML Engine]
    Strategy -->|NG / Error| Rule[Rule-based Fallback]
```

---

## 12. Feature Engineering / Analysis / Health Score

### 12.1 Feature Engineering

```text
features/
├── daily_features.py
├── weekly_features.py
├── nutrition_features.py
├── weight_features.py
├── sleep_features.py
└── workout_features.py
```

可能な限り副作用を持たない純粋な処理として実装し、Unit TestおよびML Dataset生成で再利用可能とする。

### 12.2 Analysis

```mermaid
flowchart LR
    F[Features] --> A["[Weight / Nutrition / Sleep / Workout Analyzer]"]
    A --> AR[Analysis Result]
    AR --> HS[Health Score]
```

Analyzerは可能な限り決定論的に実装する。

### 12.3 Health Score

Nutrition/Weight/Sleep/Workout各Scoreを統合してHealth Scoreとする。医療診断を目的とせず、本システム独自の健康管理支援指標として扱う。

---

## 13. Recipe Architecture

```mermaid
flowchart LR
    RS[Recipe Service] --> RI[Recipe Input]
    RI --> PB[Prompt Builder]
    PB --> AI[AIProvider]
    AI --> SO[Structured Output]
    SO --> PV[Pydantic Validation]
    PV --> DM[Recipe Domain Model]
    DM --> RR[Recipe Repository]
    RR --> DB[(PostgreSQL)]
```

生成済みRecipeはCacheを利用し、不要なAI API呼び出しを抑制する。レシピ履歴はUI上で開閉式のアコーディオンとして一覧し、個別に削除できる(`RecipeService.delete_recipe`。紐づくRecipeIngredientはORMのcascadeで合わせて削除される)。Recipe作成時など複数Repositoryにまたがる更新では、Unit of Workによって1つのトランザクションとして扱う。

---

## 14. Domain / ORM Separation & Mapping

Domain ModelとDatabase ORM Modelは同一モデルを必須とせず分離する。

```mermaid
flowchart LR
    DM[Domain Model] <--> Mapping[Mapping Function]
    Mapping <--> ORM[SQLAlchemy ORM Model]
```

`Mapped` / `mapped_column` / `ForeignKey` / Index / Database Constraint / Relationship / Cascade / Database-specific type / Persistence metadataはORM側の責務とし、Domain側では直接扱わない。

初期実装では明示的な変換関数(`to_domain` / `to_orm`)による単純なMappingを基本とする。共通Mapperインターフェースの導入は、実装時の重複量と可読性を確認したうえで判断する。**過度な抽象化は初期段階では避ける。**

---

## 15. Unit of Work / Transaction Architecture

複数Repositoryにまたがる更新処理では、1つのSQLAlchemy Sessionを共有し、1つのトランザクションとして扱う。

```mermaid
flowchart TD
    Service --> UoW[Unit of Work]
    UoW --> RepoA[Repository A]
    UoW --> RepoB[Repository B]
    UoW --> RepoC[Repository C]
    RepoA --> Session[SQLAlchemy Session]
    RepoB --> Session
    RepoC --> Session
    Session --> DB[(PostgreSQL)]
```

基本フロー：`Service → UoW begin → Repository operations → 成功時commit / 失敗時rollback`

Repositoryは原則として独自にSessionを生成・commit・rollbackしない。Transactionの基本的な責務はService / Unit of Work側に置く。

例：Recipe作成時、RecipeRepositoryとRecipeIngredientRepositoryは単一Sessionを共有し、片方の保存に失敗した場合は全体をRollbackすることで部分的更新を防止する。

実装は`repositories/sqlalchemy/unit_of_work.py`の`SqlAlchemyUnitOfWork`。`with`ブロックに入るたびに新しいSessionを生成して全Repositoryへ注入し、ブロック終了時にSessionを閉じる。ブロック内で`commit()`が呼ばれなかった場合、または例外が発生した場合はrollbackする。Serviceは`uow_factory`(`repositories/sqlalchemy/factory.py`の`build_uow_factory()`)を受け取り、ユースケースごとに1つのUnit of Workを開く。読み取りしか許さない経路(分析エージェント)では`build_uow_factory(read_only=True)`を使い、書き込みをDBに拒否させる(`commit()`も例外になる)。

---

## 16. Dependency Direction

```mermaid
flowchart LR
    P[Presentation] --> S[Service]
    S --> D[Domain]
    R[Repository] --> D
    R --> I[Infrastructure]
```

より具体的には、`Service → Repository Interface ← Repository Implementation → SQLAlchemy → PostgreSQL`。ServiceからRepositoryの抽象へ依存し、具体的なDatabase実装への依存を分離する。

---

## 17. External Service Dependencies

PostgreSQL Provider / Gemini API / Streamlit Community Cloud / MLflow。これらの具体的な実装・接続情報をDomainへ持ち込まない。

---

## 18. Testing Architecture

```text
Domain      → Unit Test
Service     → Unit Test
Repository  → Repository Test
AI Provider → FakeAIProvider Test
Database    → Integration Test
Application → E2E Test
```

重要なテスト対象：user_id分離、Repository境界、Transaction境界、Unit of Work、Rollback、AI Retry/Timeout/Validation、ML / Rule-based切り替え、Fallback、Authentication、Session State。

**テスト用DBの保護**: `tests/unit/test_migrations.py`は`DATABASE_URL`のDBに対して全テーブルのdrop/再作成を行い、`tests/integration/`も実データを書き込む。日常用DBを巻き込まないよう、以下の多層防御を置く。

* `.env.test`が存在すれば、`tests/conftest.py`が`DATABASE_URL`をテスト専用DBへ上書きする
* ローカルの品質チェックは`.claude/skills/check/check.sh`(Claude Codeの`/check`スキル)で行う。`DATABASE_URL`を到達不能なlocalhostへ差し替え、`test_migrations.py`を除外して実行する
* Claude CodeのPreToolUse hook(`.claude/hooks/guard_pytest_db.py`)が、`.env.test`が無い状態でのpytest実行を(`DATABASE_URL`をlocalhostへ上書きしている場合を除き)ブロックする

---

## 19. Configuration & Logging

環境固有設定(`DATABASE_URL`、`GEMINI_API_KEY` 等)をコードへハードコードせず、環境変数等から取得する。

Application全体で適切なLoggingおよびException Handlingを実装する。対象：Database Error / Transaction Error / Validation Error / Authentication Error / AI API Error / Timeout / Rate Limit / ML Prediction Error。内部エラー情報とユーザー向けエラーメッセージは適切に分離する。

---

## 20. ディレクトリ構成

```text
Python-Smart-Health-Intelligence-Platform/
├── .github/
│   └── workflows/
│       ├── ci.yml                     # Lint/型チェック/テスト(Postgresサービスコンテナ付き)
│       └── ml-weight-readiness.yml    # Weight ML実データ蓄積状況の週次チェック
│
├── src/
│   └── health_intelligence/
│       ├── __init__.py
│       ├── domain/
│       │   ├── __init__.py
│       │   ├── models/
│       │   │   ├── __init__.py
│       │   │   ├── user.py
│       │   │   ├── health_log.py
│       │   │   ├── meal_log.py
│       │   │   ├── workout_log.py
│       │   │   ├── sleep_log.py
│       │   │   ├── weight_log.py
│       │   │   ├── learning_log.py
│       │   │   ├── ingredient.py
│       │   │   ├── recipe.py
│       │   │   ├── recipe_ingredient.py
│       │   │   ├── goal.py
│       │   │   ├── task.py
│       │   │   ├── daily_plan_item.py
│       │   │   ├── daily_task_log.py
│       │   │   ├── daily_journal.py
│       │   │   └── note.py
│       │   └── enums.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── user_service.py
│       │   ├── health_service.py
│       │   ├── meal_service.py
│       │   ├── workout_service.py
│       │   ├── sleep_service.py
│       │   ├── weight_service.py
│       │   ├── learning_service.py
│       │   ├── goal_service.py
│       │   ├── task_service.py
│       │   ├── daily_journal_service.py
│       │   ├── note_index_service.py  # メモ検索用データの作成(10.3節)
│       │   ├── backfill_note_embeddings.py  # 既存メモの一括登録
│       │   ├── recommendation_service.py
│       │   └── recipe_service.py
│       ├── repositories/
│       │   ├── __init__.py
│       │   ├── protocols.py          # Repository Interface(Protocol)
│       │   ├── unit_of_work.py       # Unit of Work Interface(Protocol)
│       │   └── sqlalchemy/           # 具体的な実装
│       │       ├── user_repository.py
│       │       ├── health_log_repository.py
│       │       ├── meal_log_repository.py
│       │       ├── workout_log_repository.py
│       │       ├── sleep_log_repository.py
│       │       ├── weight_log_repository.py
│       │       ├── learning_log_repository.py
│       │       ├── ingredient_repository.py
│       │       ├── recipe_repository.py
│       │       ├── recipe_ingredient_repository.py
│       │       ├── goal_repository.py
│       │       ├── task_repository.py
│       │       ├── daily_plan_item_repository.py
│       │       ├── daily_task_log_repository.py
│       │       ├── daily_journal_repository.py
│       │       ├── note_embedding_repository.py
│       │       ├── bounds.py
│       │       ├── factory.py
│       │       └── unit_of_work.py
│       ├── database/
│       │   ├── connection.py
│       │   ├── schema.py
│       │   └── migrations/
│       ├── features/
│       ├── analysis/
│       ├── recommendation/
│       ├── ai/                    # AIProvider(Gemini/Fake)・埋め込み・Retry方針・Recipe Cache
│       ├── insight_agent/         # 分析エージェント(10.3節)
│       │   ├── factory.py         # 組み立て
│       │   ├── loop.py            # LLM ⇄ ツールのループ
│       │   ├── llm/               # LLMProvider(Gemini/ルールベースFake)
│       │   ├── services/          # 日次テーブル・統計・所見・メモ検索
│       │   └── tools/             # LLMに見せるツールとグラフ仕様
│       ├── auth/
│       ├── ml/
│       ├── config.py
│       └── logging_config.py
│
├── app/
│   ├── streamlit_app.py       # st.navigation()によるルーター
│   ├── auth_guard.py          # 認証ガード・言語切り替えUI
│   ├── i18n.py                # 6.6節
│   ├── services.py            # DIコンテナ(Service/UoWの組み立て)・読み取りキャッシュ・prefetch(7.4節)
│   ├── views/                 # login / dashboard / today / insight / goals / csv_import / recipe
│   └── components/
│
├── tests/
├── data/
├── .claude/
│   ├── settings.json          # Claude Code設定(PreToolUse hookの登録)
│   ├── hooks/
│   │   └── guard_pytest_db.py # .env.test無しのpytest実行をブロック(18章)
│   └── skills/
│       ├── check/             # /check: lint・型・i18n・Unit Testの一括実行
│       └── db-health/         # /db-health: 本番DBの読み取り専用点検
├── docs/
│   ├── architecture.md
│   └── requirements.md        # ER図は14.1節に統合
│
├── .env.example
├── .gitignore
├── README.md              # English(メイン)
├── README.ja.md           # 日本語版
├── pyproject.toml
├── uv.lock
└── LICENSE
```

ディレクトリ構成は実装フェーズで責務に応じて調整する。

---

## 21. アーキテクチャ上の重要な設計原則

1. Domainは外部サービスから独立させる
2. UIからRepositoryへ直接アクセスしない
3. Serviceにユースケースを集約する
4. Repositoryにビジネスロジックを持たせない
5. Domain ModelとORM Modelを分離する
6. Pydanticは外部境界、dataclassはDomain / 内部処理を基本とする
7. `user_id`をユーザーデータのアクセス境界とする
8. Session Stateに永続データを保存しない
9. AI Providerを抽象化する
10. FakeAIProviderによってAI処理をテスト可能にする
11. Rule-based RecommendationをBaselineとして維持する
12. ML Pipelineを構築・評価する
13. ML採用は評価結果に基づいて決定する
14. ML採用時もRule-based Fallbackを保持する
15. ML Pipelineはまず1領域で確立する
16. PostgreSQL Providerへの依存をInfrastructureに閉じ込める
17. Secretsをソースコードへ保存しない
18. CIで品質を継続的に検証する
19. 複数Repositoryにまたがる更新はUnit of Workで管理する
20. Repositoryが独自にcommit / rollbackを行わない
21. Database固有の情報をDomain Modelへ漏洩させない
22. DomainとORM間の変換責務を明確にする
23. 過度な抽象化を避け、必要になった段階で共通化する
