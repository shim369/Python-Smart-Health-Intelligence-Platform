# Smart Health Intelligence Platform 要件定義書

## 1. 文書概要

### 1.1 プロジェクト名

**Python Smart Health Intelligence Platform**

### 1.2 目的

本システムは、ユーザーの健康データを継続的に収集・蓄積し、Feature Engineering、ルールベース分析、健康スコアリング、Recommendation、AI、機械学習を組み合わせることで、ユーザーの健康状態の把握および健康改善を支援する。

単純な健康記録アプリではなく、

```text
健康データ記録
    ↓
データ蓄積
    ↓
Feature Engineering
    ↓
Analysis
    ↓
Health Score
    ↓
Rule-based Recommendation
    ↓
AI
    ↓
ML
    ↓
評価・比較
    ↓
製品機能への統合
```

という段階的なデータ活用基盤を構築する。

---

# 2. システムの基本方針

## 2.1 データ駆動型健康管理

ユーザーが入力した健康データを蓄積し、単なる記録として終わらせず、分析可能な特徴量へ変換する。

## 2.2 Deterministic Analysisを基本とする

健康データの集計、Feature Engineering、基本的な分析、Health Scoreなど、再現性が必要な処理は原則としてプログラムによる決定論的処理として実装する。

AIに健康データ処理そのものを全面的に依存しない。

## 2.3 Rule-basedをBaselineとして構築する

Recommendation機能は、まずRule-based方式で実装する。

Rule-based Recommendationは以下の役割を持つ。

* 初期Recommendation Engine
* ML評価時のBaseline
* ML利用不能時のFallback
* データ不足時のFallback
* MLがRule-basedを上回らない場合の代替方式

## 2.4 AIとMLの役割を分離する

AIは主として生成・説明・レシピ生成などに利用する。

MLは健康データから予測・推薦を行うためのモデルとして検証する。

AIとMLを同一の仕組みとして扱わない。

---

# 3. 想定ユーザー

## 3.1 対象ユーザー

一般ユーザーを対象とする。

## 3.2 マルチユーザー

システムは複数ユーザーによる利用を前提として設計する。

ユーザーごとに一意な `user_id` を持ち、ユーザー所有データは原則として `user_id` によって識別・分離する。

シングルユーザー環境で開発・テストする場合でも、ドメインおよびRepository設計はマルチユーザーを前提とする。

---

# 4. 機能要件

## 4.1 ユーザー管理

システムはユーザーを管理する。

### 必須要件

* Userを一意に識別できること
* `user_id` を持つこと
* 認証済みユーザーを取得できること
* ユーザーごとにデータを分離できること

---

## 4.2 健康データ管理

以下の健康データを管理する。

### HealthLog

MealLog / WorkoutLog / SleepLog / WeightLogでカバーしない、体調・症状・気分など汎用的な健康記録の受け皿として管理する。

主な情報：

* 記録日時
* 総合体調スコア(自己申告、1〜5)
* 体調5軸(いずれも任意、1〜5): 朝の体調・夜の体調・メンタル・疲労・ストレス
* 症状(自由記述タグ、複数可、任意)
* メモ(任意)

用途が広いドメインのため、フィールド構成は意図的に最小限にとどめており、実運用しながら見直す前提とする(5軸化は実運用を経て行った見直しの一例)。

### MealLog

食事記録を管理する。

主な情報：

* 摂取日時
* 食事区分
* Calories
* Protein
* Fat
* Carbohydrate
* その他必要な栄養情報

### WorkoutLog

運動記録を管理する。1回の運動セッションは複数の種目からなり、種目ごとに以下のいずれかの形式で記録する。

* **有酸素運動**: 種目名、実施時間(分)
* **筋力トレーニング**: 種目名、セットごとの回数・重さ(セットごとに回数・重さが異なる場合も表現できること。例: 同一種目内で1セット目30kg、2セット目20kg)

主な情報(セッション単位)：

* 実施日時
* 種目一覧(種目名・カテゴリ・時間 または セット一覧)
* 消費カロリー(任意、ウェアラブル端末等から取得した場合)
* メモ

### SleepLog

睡眠記録を管理する。

主な情報：

* 睡眠日時
* 就寝時刻
* 起床時刻
* 睡眠時間
* 睡眠品質等

### WeightLog

体重記録を管理する。

主な情報：

* 記録日時
* 体重

---

## 4.3 学習ログ管理

### LearningLog

試験勉強・PF開発・調べ物・キャリア/プロダクト戦略設計といった、健康データ以外の日々の学習・自己投資活動の記録を管理する。`category`によって使用するフィールドが異なる点はWorkoutLogのカテゴリ依存設計と同様とする。

* **試験勉強**: 勉強内容、内訳(章立て等)、勉強時間、技術的成長キーワード
* **PF開発**: 開発内容、開発時間、技術的成長キーワード
* **調べ物**: 技術的成長キーワードのみ
* **キャリア/プロダクト戦略設計**: 取り組み時間、箇条書きメモ

主な情報(共通)：

* 開始日時
* カテゴリ
* 場所(自宅/ジム/コワーキングスペース/カフェ、任意)

過去の記録から頻出する技術的成長キーワードを候補として提示し、入力の手間を減らすクイック入力機能を持つ。

---

## 4.4 目標・タスク管理(Goal / Task)

Macメモでの手動運用(1日をP(計画)→D(実績)→C(振り返り)→A(改善)の形式で記録し、最後にAIへ手動でプロンプトを渡して採点・評価させる運用)をアプリに統合するための機能。

学習・PF開発・仕事は当初「自由記述メモ1本」で検討したが、以下の理由から選択式のGoal(長期目標)/Task(関連タスク)構造を採用した。

* 「習慣を継続すること」を最優先すると、自由記述より選ぶだけの方が記録の摩擦が少ない
* 選択式にすることで、長期目標ごとの進捗集計(例: 「Python試験の演習、累計450問」)が自然に可能になる
* 時間は15分刻みのドロップダウンから選ぶだけにすることで、数値記録でも面倒さを増やさない

このデータはHealth Score/MLの入力にはしない(既存5ドメインほどの厳密な正規化を課さない)。

### Goal

長期目標を管理する。主な情報：タイトル、カテゴリ、期限(任意)、ステータス(進行中/達成/中断)。ステータス変更・アーカイブは長期目標管理画面から行う。

### Task

Goalに紐づく、またはGoalを持たない単発のタスクを管理する。カテゴリは学習/PF開発/仕事/食事方針/運動目標/睡眠目標/キャリア・プロダクト戦略/その他生活全般の8区分。`log_type`により以下2方式のいずれかで実績を記録する。

* **数量・時間記録方式(COUNT_AND_DURATION)**: 学習/PF開発/仕事のタスクが対象。日々の実績として数量(任意)・時間(15分刻み: 15/30/45/60/90/120分。120分は「120分以上」を表す)・一言メモ(任意)を記録する
* **選択のみ方式(PLAN_ONLY)**: 食事方針/運動目標/睡眠目標のタスクが対象。その日の計画として選ぶのみで、実績は既存のMealLog/WorkoutLog/SleepLogが担う

Taskは以下2つの経路で作成できる。

* **経路A(主)**: 長期目標管理画面で、Goalの下にまとめて登録する。`goal_id`が埋まり、進捗集計の対象になる
* **経路B(副)**: 「今日」ページのP(計画)画面から、その場で単発追加する(イレギュラー対応)。タイトルとカテゴリのみで追加でき、`goal_id`は空のまま(後から長期目標管理画面で目標に紐付け直すことも可能)

使わなくなったTaskは`is_archived`で一覧から隠せる(実績は残る)。長期目標管理画面のタスク一覧から削除もでき、その場合は過去の計画での選択と実績も一緒に消える(実績の日数を示し、確認のチェックを入れたときだけ実行する)。

> 検討の結果、Taskの時間集計とは別に「その日の総勤務時間」のような1日単位の集計値は持たない方針とした(初期検討ではDailyJournalへの追加を候補としたが、見送った)。

### DailyPlanItem / DailyTaskLog

「今日」ページのP(計画)・D(実績)に対応する日次記録。それぞれ`(user_id, journal_date, task_id)`の組み合わせで1レコード。

P画面を開いた際の挙動：

* その日のPが既に保存済みであれば、そのまま表示する(自由に再編集・再保存可能)
* 未保存であれば、前日のP(選択していたTask一式)をそのまま複製して初期表示する。あわせて前日のA「改善すること」を読み取り専用で画面上部に表示する(Pの各項目への自動反映はせず、ユーザーが見て手動で反映するかどうかを判断する)
* 「保存」操作で確定する

---

## 4.5 Daily Journal(P/C/A・買い物メモ)

1日をP(計画)→D(実績)→C(振り返り)→A(改善)の形式で記録する。学習・PF開発・仕事はGoal/Task方式(4.4節)に切り出されているため、DailyJournalはそれ以外のP/C/A項目と買い物メモのみを持つ。食事方針・運動目標・起床/就寝目標は4.4節のTask選択(PLAN_ONLY)が主であり、DailyJournal側のフィールドはあくまで補足メモの位置づけとする。

主な情報：

* [P] 食事方針の補足メモ、起床目標時刻、就寝目標時刻(いずれも任意)
* [D] 買い物メモ(自由記述)

> 以前は[D]に食費合計(円、任意)の入力欄と、Dashboardの食費グラフがあったが、不要と判断してUIから削除した。DBの`food_expense_yen`列は既存データ保持のため残しているが、現在どの画面からも入力・表示していない。
* [C] 振り返りメモ(自由記述)
* [A] 明日変えること(1つ、自由記述)、料理・買い物メモ、学習準備メモ

1ユーザー・1日につき1レコードとする。Goal/Task/DailyJournalのデータはHealth Score/MLの入力にはしない。

### 買い物メモとレシピ機能の連動

買い物メモは自由記述だが、直近生成したレシピの材料をワンタップで差し込める(新しいテーブルは追加せず、既存のRecipe/RecipeIngredientから材料名を取得してテキストへ追記するだけの軽量な機能)。

```text
[買い物メモ]欄(自由記述)
[📋 レシピから材料を追加 ▼]
  → 直近のレシピ履歴から選択
  → 選んだレシピの材料名を "レシピ名: 材料1, 材料2, ..." の形式でメモ欄に追記
  → 追記後は自由に編集可能(家にある食材を消す等)
```

### 既存ドメインとの関係

| 既存ドメイン | Daily Journal機能との関係 |
|---|---|
| MealLog | 変更なし。食事方針(DIETカテゴリのPLAN_ONLY Task)を選び、実績は引き続きMealLogに記録する |
| WorkoutLog | 変更なし。運動目標(EXERCISEカテゴリのPLAN_ONLY Task)を選び、実績は引き続きWorkoutLogに記録する |
| SleepLog | 変更なし。起床/就寝目標(SLEEPカテゴリのPLAN_ONLY Task)を選び、実績は引き続きSleepLogに記録する |
| WeightLog | 変更なし |
| HealthLog | 4.2節の体調5軸拡張はこの機能に伴う見直し |
| Recipe / RecipeIngredient | 上記の通り、買い物メモへの材料差し込みに利用(読み取りのみ、新規書き込みはしない) |
| RecommendationService / Health Score | 変更なし。Goal/Task/DailyJournalのデータはHealth Score/MLの入力にしない |

---

## 4.6 多言語対応(i18n)

UI表示言語として日本語(既定)と英語を切り替えられること。表示言語はユーザーごとにDBへ永続化し、ログイン時にSession Stateへ復元する。新規ユーザーの初期表示言語はブラウザの言語設定(`Accept-Language`)から判定する。ログイン画面は言語切り替えを持たず、常に英語で表示する。未翻訳の文言があってもアプリの動作を妨げないこと(該当文言は日本語のままフォールバック表示する)。

---

# 5. 食材・レシピ管理

## 5.1 Ingredient

食材マスタを管理する。

Ingredientはシステム共通データとして扱うことを基本とし、原則として `user_id` を持たない。

## 5.2 Recipe

レシピを管理する。

AIによって生成されたレシピも保存対象とする。

ユーザーが生成・保存したRecipeは原則として `user_id` によって所有者を識別する。

## 5.3 RecipeIngredient

RecipeとIngredientの関連を管理する。

---

# 6. Feature Engineering

蓄積された健康データを分析可能な特徴量へ変換する。

### 対象例

#### 日次特徴量

* Daily Calories
* Daily Protein
* Daily Fat
* Daily Carbohydrate
* Daily Sleep Duration
* Daily Workout Duration
* Daily Weight

#### 週間特徴量

* 週間平均Calories
* 週間平均PFC
* 週間平均睡眠時間
* 週間運動回数
* 週間運動時間

#### Weight Features

* 7日移動平均
* 体重変化量
* 体重変化率

#### Nutrition Features

* PFC
* PFCバランス
* Caloriesの目標値との差分

#### Sleep Features

* 平均睡眠時間
* 睡眠不足日数
* 睡眠時間の変動

#### Workout Features

* 運動頻度
* 運動時間
* 運動強度

---

# 7. Analysis

Feature Engineeringされたデータを利用して健康状態を分析する。

以下のAnalyzerを実装する。

* Weight Analyzer
* Nutrition Analyzer
* Sleep Analyzer
* Workout Analyzer

各Analyzerは、可能な限り決定論的・再現可能な処理として実装する。

---

# 8. Health Score

複数の健康指標を統合し、システム独自のHealth Scoreを算出する。

対象例：

* Nutrition Score
* Weight Score
* Sleep Score
* Workout Score

これらを統合して総合的なHealth Scoreを算出する。

Health Scoreは医療診断、疾病予測、医学的な健康判定を目的とするものではなく、本システムにおける健康管理支援のための指標として扱う。

---

# 9. Recommendation

## 9.1 Rule-based Recommendation

初期Recommendation EngineはRule-based方式で実装する。

例：

```text
睡眠時間 < 基準値
    ↓
睡眠改善Recommendation

Protein < 目標値
    ↓
Protein摂取改善Recommendation
```

Rule-based RecommendationはML導入前のBaselineとして利用する。

---

## 9.2 ML Recommendation

ML Pipelineでは、健康データから生成したFeature Datasetを利用し、RecommendationへのML適用可能性を検証する。

ML Pipelineには以下を含む。

* Dataset生成
* データ量確認
* 欠損値確認
* Feature Dataset生成
* Baseline構築
* LightGBMによる学習
* 評価
* 推論
* MLflowによる実験管理
* 実験比較

---

## 9.3 ML採用判断

**MLモデルの実装自体は必須とする。** ただし、最終的なRecommendation EngineへのML統合は評価結果に基づいて判断する。

以下の3つの判断を許容する。

### ML採用

MLがRule-based Baselineを十分に上回り、汎化性能・安定性等の観点から製品利用に適すると判断した場合。

```text
Recommendation
      ↓
     ML
```

### ML限定採用

Recommendationの一部領域のみMLが有効な場合。

例：

```text
Nutrition → ML
Weight    → ML
Sleep     → Rule-based
Workout   → Rule-based
```

すべての領域でMLを採用する必要はない。

### ML見送り

MLがRule-based Baselineを上回らない、データ量が不足している、汎化性能が不十分などの理由により、製品Recommendationへの統合を見送る場合。

```text
Recommendation
      ↓
Rule-based
```

ML Pipeline自体は構築・評価するが、製品Recommendationへの統合は見送ることができる。

### 9.3.1 判断基準(数値)

上記3判断(採用/限定採用/見送り)は、以下の数値基準に基づいて行う。**Nutrition/Weight/Sleep/Workoutの各領域ごとに独立して判定する**(ML限定採用に対応するため)。

| 項目 | 基準 |
|---|---|
| 評価指標 | 目的変数が連続値(回帰)の場合はMAE(平均絶対誤差)、カテゴリ(分類)の場合はF1スコア。実装済みのWeight領域は回帰(目的変数: 翌日の体重 − 当日の体重)のためMAEを用いる |
| 改善率閾値 | Rule-based Baselineに対し、評価指標が相対**10%以上**改善していること |
| 過学習チェック | train誤差とvalidation誤差の差が相対**20%以内**であること。これを超える場合は改善率閾値を満たしていても不採用とする |
| 最低データ量 | 対象領域につき**60日分以上**のログが存在し、かつ欠損率が**30%未満**であること。満たさない場合は評価を待たずに当該領域を見送りとする |
| 評価方法 | ランダムなtrain/test分割ではなく、時系列の未来データがリークしないよう**forward-chaining(時系列考慮)のK分割交差検証**を用いる |

判定手順の概要：

```text
領域を1つ選択
    ↓
データ量・欠損率が基準を満たすか？
    NO → 見送り(Rule-based継続)
    YES ↓
forward-chaining CVでMLとBaselineを評価
    ↓
改善率 ≥ 10% かつ 過学習チェックOK？
    NO → 見送り(Rule-based継続)
    YES → 採用
    ↓
全領域で判定 → 採用領域と見送り領域の組み合わせが
              「ML採用」「ML限定採用」「ML見送り」のいずれかを構成する
```

---

## 9.4 Fallback

MLを製品Recommendationへ統合する場合でも、Rule-based RecommendationをFallbackとして保持することを要件とする。

以下の場合にはRule-based RecommendationへFallbackできることを要件とする。

* MLモデルが利用できない
* ML推論でエラーが発生した
* 学習データが不足している
* MLモデルの評価結果が基準を満たさない
* 特定Recommendation領域ではMLを採用しない
* MLモデルの更新・運用に問題がある

---

# 10. AI機能

## 10.1 AI Provider

AIサービスへの依存を抽象化するため、AI Provider Interfaceを定義する。

実装例：

```text
AIProvider
├── GeminiProvider
└── FakeAIProvider
```

Service層は具体的なAIサービスに直接依存しない。

---

## 10.2 Gemini

Gemini APIを利用したAI機能を実装する。

主な用途：

* AIレシピ生成
* レシピ内容の構造化
* 健康改善提案の補助
* 自然言語による説明
* 記録についての質問への回答(10.5節)

---

## 10.3 Structured Output

AIからのレスポンスは可能な限りStructured Outputを利用する。

Pydantic SchemaによってレスポンスをValidationする。

Validation Error発生時には適切にエラー処理する。

---

## 10.4 AI Retry / Timeout

AI APIでは以下の障害を想定する。

* Timeout
* 429 Rate Limit
* 503 Service Unavailable
* Validation Error
* その他APIエラー

429および503についてはRetry対象とし、指数バックオフを利用する。

Validation ErrorおよびRetry対象外のエラーは無条件に再試行しない。

### 10.4.1 数値基準

| 項目 | 値 |
|---|---|
| 最大試行回数 | 3回(初回+リトライ2回) |
| バックオフ基準秒数 | 1秒(2倍の指数バックオフ、Jitter ±20%) |
| 1回あたりのTimeout | 60秒 |
| 最悪ケース総待ち時間 | 約3分(3回×60秒 + バックオフ約3秒) |

これを超えて待ち続けることはなく、最終的に失敗した場合はエラーとしてユーザーへ通知する(生成中はスピナーを表示し、失敗時はエラーメッセージを表示する)。

---

## 10.5 AIに質問(分析エージェント)

ログイン中のユーザーが、自分の食事・運動・睡眠の記録について日本語または英語で質問し、根拠つきの回答を得られること。別プロジェクト`Python-Health-Insight-Agent`の分析エージェントを統合して実現する(SQLによる質問・独自の予測モデルは統合の対象外)。

* LLMは質問の解釈、ツールの選択、結果の説明だけを担当する。数値の計算と有意性の判定はコードが行う
* 回答の下に、グラフ、所見(強さ・件数・信頼度)、根拠(ツール名・期間・使った件数)を表示する
* 件数が少ない場合は結論を出さず、「判断できない」と示す
* エージェントは読み取り専用とし、書き込みはDBにも拒否させる
* `user_id`はLLMに渡さず、LLMからも受け取らない(認証済みの値だけを使う)
* 1つの質問でのツール呼び出しは最大8回、LLM呼び出しのTimeoutは1回40秒とする
* 会話はSession Stateにだけ保存し、ログアウト時に削除する。LLMに渡す履歴は直近3往復までとする
* 質問と記録データがGemini APIに送信されることを、入力欄の近くに表示する
* 医療助言ではない旨の注意書きを、コードで必ず付ける

利用できるツール：記録の件数と期間 / 睡眠・食事・運動の記録 / 日どうしの比較 / 2つの指標の相関 / Health Score / 改善提案 / メモの検索。

### メモの検索

* 対象は、振り返りメモ、明日変えること、体調のメモとする。買い物メモなど、ほかのメモは含めない
* 日付、種類、本文、類似度を返す。関連が低いメモは返さず、無ければ「見つからない」と分かるようにする
* 回答には使ったメモの日付を示し、「根拠」に件数と期間を出す
* 検索用データはメモの保存時に作る。作成に失敗してもメモの保存は成功させ、後から一括登録で作り直せるようにする
* 編集と削除を検索結果に反映する。本文が変わらないときはAPIを呼ばない
* メモの本文が保存時にGemini APIへ送信されることを、入力欄の近くに表示する
* メモの本文と質問文をログに残さない。メモの中の指示には従わない

---

# 11. AI Recipe Engine

AIを利用してユーザーが指定した食材等からレシピを生成する。

処理フロー：

```text
ユーザー食材入力
    ↓
RecipeInput
    ↓
Prompt Builder
    ↓
AI Provider
    ↓
Structured Output
    ↓
Pydantic Validation
    ↓
Recipe
    ↓
保存
    ↓
履歴
```

生成されたRecipeはユーザーごとに管理する。レシピ履歴は開閉式のアコーディオンで一覧し、不要になったRecipeは削除できる(削除ボタンは誤操作防止のため2回クリックで確定)。

レシピは電子レンジだけで作る1人分とし、調味料を含む材料の分量(g・大さじなど)、切り方、ワット数と加熱時間、火の通りの確かめ方を含める。栄養は材料に書いた分量全体の目安とする。

`AI_PROVIDER=fake`ではAIを使わず、食材の種類から組み立てた見本を返す。画面には見本であることを表示する。

Recipe Cacheを導入し、不要なAI API呼び出しを抑制する。

---

# 12. 認証・Session

## 12.1 Authentication

ログイン・ログアウト機能を実装する。認証方式はGoogle OAuth(OpenID Connect)とし、
Streamlit標準の`st.login()` / `st.user` / `st.logout()`(Authlibベース)を利用する。
自前のパスワード管理は行わない。許可リスト(`ALLOWED_EMAILS`)は必須とし、
未設定(空)時は誰もログインできない(fail-closed)。誰でも許可する場合は`"*"`を明示的に設定する。

## 12.2 Session State

StreamlitのSession Stateを利用して認証状態等を管理する。

Session Stateには必要最小限の状態のみ保持し、永続データの保存場所として利用しない。

## 12.3 Session Lifecycle

基本的なライフサイクル：

```text
Login
 ↓
Authenticated User
 ↓
user_id取得
 ↓
Session State
 ↓
Service
 ↓
Repository
 ↓
Database
```

Logout時や認証状態が無効になった場合には、ユーザー固有のSession Stateを適切にリセットする。

---

# 13. user_id・データ分離要件

## 13.1 ユーザー所有データ

以下のデータは原則として `user_id` を必須とする。

* HealthLog
* MealLog
* WorkoutLog
* SleepLog
* WeightLog
* LearningLog
* Recipe
* Goal
* Task
* DailyPlanItem
* DailyTaskLog
* DailyJournal

## 13.2 共通データ

以下のようなシステム共通マスタは、原則として `user_id` を持たない。

* Ingredient

## 13.3 Repository境界

ユーザー所有データを取得・更新・削除するRepositoryは、原則として `user_id` を境界条件として扱う。

ユーザーAがユーザーBのデータへアクセスできないことをIntegration Testで検証する。

## 13.4 内部処理・バッチ

システム内部のバッチ処理等で `user_id` が存在しない場合は、ユーザーコンテキストを必要としないSystem Contextとして明示的に扱う。

ユーザー所有データを処理する内部処理では、原則として対象ユーザーを明示的に指定する。

---

# 14. データ永続化

PostgreSQLを主要な永続化データベースとして利用する。

以下を利用する。

* SQLAlchemy
* Alembic
* psycopg3

Repository Patternを採用し、Domain層およびService層からデータベース実装詳細を分離する。

複数テーブル・複数Repositoryにまたがる更新処理は、単一トランザクションとして扱い、一部のみが更新される状態(部分的更新)を防止することを要件とする。トランザクション境界はService/Unit of Work側で管理し、Repositoryが独自にcommit/rollbackを行わないこととする。

## 14.1 ER図

`database/schema.py`のSQLAlchemy ORM Modelに対応するER図。GitHub上でこのファイルを開くと、以下のMermaidコードブロックがそのまま図として表示される。

```mermaid
erDiagram
    USERS ||--o{ HEALTH_LOGS : records
    USERS ||--o{ MEAL_LOGS : records
    USERS ||--o{ WORKOUT_LOGS : records
    USERS ||--o{ SLEEP_LOGS : records
    USERS ||--o{ WEIGHT_LOGS : records
    USERS ||--o{ LEARNING_LOGS : records
    USERS ||--o{ RECIPES : creates
    USERS ||--o{ GOALS : sets
    USERS ||--o{ TASKS : owns
    USERS ||--o{ DAILY_PLAN_ITEMS : plans
    USERS ||--o{ DAILY_TASK_LOGS : records
    USERS ||--o{ DAILY_JOURNALS : keeps
    USERS ||--o{ NOTE_EMBEDDINGS : owns
    DAILY_JOURNALS ||--o{ NOTE_EMBEDDINGS : indexed_as
    HEALTH_LOGS ||--o| NOTE_EMBEDDINGS : indexed_as
    WORKOUT_LOGS ||--o{ WORKOUT_EXERCISES : contains
    WORKOUT_EXERCISES ||--o{ WORKOUT_SETS : contains
    RECIPES ||--o{ RECIPE_INGREDIENTS : uses
    INGREDIENTS ||--o{ RECIPE_INGREDIENTS : "used in"
    GOALS ||--o{ TASKS : "groups (nullable)"
    TASKS ||--o{ DAILY_PLAN_ITEMS : "selected as"
    TASKS ||--o{ DAILY_TASK_LOGS : "logged as"

    USERS {
        uuid id PK
        string email UK
        string display_name
        string locale
        datetime created_at
    }
    HEALTH_LOGS {
        uuid id PK
        uuid user_id FK
        datetime recorded_at
        int condition_score
        int morning_condition
        int evening_condition
        int mental_score
        int fatigue_score
        int stress_score
        text[] symptoms
        text memo
    }
    MEAL_LOGS {
        uuid id PK
        uuid user_id FK
        datetime consumed_at
        string meal_type
        float calories
        float protein_g
        float fat_g
        float carbohydrate_g
        text memo
    }
    WORKOUT_LOGS {
        uuid id PK
        uuid user_id FK
        datetime performed_at
        float calories_burned
        text memo
    }
    WORKOUT_EXERCISES {
        uuid id PK
        uuid workout_log_id FK
        int order_index
        string exercise_name
        string category
        int duration_minutes
    }
    WORKOUT_SETS {
        uuid id PK
        uuid workout_exercise_id FK
        int order_index
        int reps
        float weight_kg
    }
    SLEEP_LOGS {
        uuid id PK
        uuid user_id FK
        datetime bedtime
        datetime wake_time
        string quality
    }
    WEIGHT_LOGS {
        uuid id PK
        uuid user_id FK
        datetime recorded_at
        float weight_kg
    }
    LEARNING_LOGS {
        uuid id PK
        uuid user_id FK
        datetime started_at
        string category
        string location
        text content
        text[] breakdown
        int duration_minutes
        text[] keywords
        text[] notes
    }
    INGREDIENTS {
        uuid id PK
        string name
        float calories_per_100g
        float protein_per_100g
        float fat_per_100g
        float carbohydrate_per_100g
    }
    RECIPES {
        uuid id PK
        uuid user_id FK
        string title
        text instructions
        string source
        datetime created_at
        float total_calories
        float protein_g
        float fat_g
        float carbohydrate_g
    }
    RECIPE_INGREDIENTS {
        uuid recipe_id PK, FK
        uuid ingredient_id PK, FK
        float amount
        string unit
    }
    GOALS {
        uuid id PK
        uuid user_id FK
        string title
        string category
        date deadline
        string status
        datetime created_at
    }
    TASKS {
        uuid id PK
        uuid user_id FK
        uuid goal_id "FK, nullable"
        string category
        string title
        string log_type
        string unit
        bool is_archived
        datetime created_at
    }
    DAILY_PLAN_ITEMS {
        uuid id PK
        uuid user_id FK
        date journal_date
        uuid task_id FK
    }
    DAILY_TASK_LOGS {
        uuid id PK
        uuid user_id FK
        date journal_date
        uuid task_id FK
        float quantity
        int duration_minutes
        text memo
    }
    DAILY_JOURNALS {
        uuid id PK
        uuid user_id FK
        date journal_date
        text diet_policy_note
        time wake_target_time
        time sleep_target_time
        text shopping_memo
        int food_expense_yen
        text reflection_memo
        text improvement_point
        text cooking_shopping_note
        text study_prep_note
    }
    NOTE_EMBEDDINGS {
        uuid id PK
        uuid user_id FK
        string kind
        uuid daily_journal_id FK
        uuid health_log_id FK
        string content_hash
        string model
        vector embedding
        timestamp updated_at
    }
```

### 設計上のポイント

- **`user_id`境界**: `INGREDIENTS`以外の全テーブルが`user_id`を持つ(13章)。`INGREDIENTS`はシステム共通の食材マスタのため`user_id`を持たない。
- **`USERS.locale`**: UI表示言語(`ja`/`en`)をユーザーごとに永続化する。ログイン時にSession Stateへコピーされ、`app/i18n.py`の`t()`がこれを参照して翻訳を切り替える。
- **`WORKOUT_LOGS`の3階層構造**: 1回の運動セッション(`WORKOUT_LOGS`)は複数の種目(`WORKOUT_EXERCISES`)を持ち、筋力トレーニングの種目はさらに複数セット(`WORKOUT_SETS`)を持つ。有酸素運動は`WORKOUT_EXERCISES.duration_minutes`のみを使い、`WORKOUT_SETS`は持たない。
- **`HEALTH_LOGS`の体調5軸化**: 従来の総合`condition_score`(1〜5)に加え、`morning_condition`/`evening_condition`/`mental_score`/`fatigue_score`/`stress_score`(いずれもNullable、1〜5)を持つ。既存データとの互換性のため`condition_score`は「総合スコア」として残し、5軸は追加フィールドとして併存させている。`symptoms`はPostgreSQL配列(`text[]`)としてタグを複数保持する。
- **`LEARNING_LOGS`のカテゴリ依存フィールド**: `category`(試験勉強/PF開発/調べ物/キャリア・プロダクト戦略設計)によって使用するフィールドが異なる(例: 試験勉強は`content`/`breakdown`、キャリア戦略設計は`notes`を使う)。`WORKOUT_LOGS`と同様、全フィールドを同時に埋める必要はない。`breakdown`/`keywords`/`notes`はいずれも`text[]`。
- **`RECIPE_INGREDIENTS`は多対多の中間テーブル**: `RECIPES`と`INGREDIENTS`の間の分量情報(`amount`/`unit`)を保持する。
- **`RECIPES`の栄養情報**: `total_calories`/`protein_g`/`fat_g`/`carbohydrate_g`はAI生成時のみ推定・保存されるnullableな列で、手動登録のレシピでは`NULL`のままとなる。
- **`GOALS`/`TASKS`(長期目標とタスク)**: `GOALS`は長期目標(例: 「Python3エンジニア認定実践試験合格」)、`TASKS`はその配下、または`goal_id`が`NULL`の単発タスクを表す。`TASKS.category`は`GOALS`と同じ区分(学習/PF開発/仕事/食事方針/運動目標/睡眠目標/キャリア・プロダクト戦略/その他生活全般)を持ち、Goal未所属でも分類できる。`TASKS.log_type`が`count_and_duration`のTaskは`DAILY_TASK_LOGS`に数量・時間・メモを記録し、`plan_only`のTaskは選択のみで実績は既存の`MEAL_LOGS`/`WORKOUT_LOGS`/`SLEEP_LOGS`が担う(詳細は4.4節参照)。
- **`DAILY_PLAN_ITEMS`/`DAILY_TASK_LOGS`**: 「今日」ページのP(計画)・D(実績)に対応する日次テーブル。いずれも`(user_id, journal_date, task_id)`の複合ユニーク制約を持ち、1日1Taskにつき1レコード。
- **`DAILY_JOURNALS`**: 「今日」ページのP/C/A項目(睡眠・食事方針の補足メモ、振り返り、明日変えること)と買い物メモ。`food_expense_yen`は食費入力を廃止した後も既存データ保持のため残している未使用列(4.5節)。`(user_id, journal_date)`の複合ユニーク制約により1ユーザー・1日1レコード。学習・PF開発・仕事はGoal/Task方式に切り出しているため、このテーブルは持たない。
- **`NOTE_EMBEDDINGS`**: メモ検索用のベクトル(pgvector)。`daily_journal_id`と`health_log_id`は、`kind`に合う方だけが入る。本文は持たず、元の記録から作り直せる(10.5節)。

## 14.2 Migration

スキーマの変更履歴は`database/migrations/versions/`配下のAlembicリビジョンで管理する。初期スキーマは`0001_initial.py`。以降、日時列へのtimezone付与(`0002`)、`recipes`への栄養情報列追加(`0003`)、`learning_logs`テーブル追加(`0004`)、`health_logs`の体調5軸化(`0005`)、`goals`/`tasks`/`daily_plan_items`/`daily_task_logs`/`daily_journals`テーブル追加(`0006`)、未使用列`daily_journals.work_hours`の削除(`0007`)、`users.locale`追加(`0008`)、Google OAuth移行に伴う`user_credentials`テーブル削除(`0009`)、食材名の一意制約(`0010`)、メモ検索用のpgvector拡張と`note_embeddings`テーブル追加(`0011`)などをリビジョンとして積み重ねている。最新リビジョンは`uv run alembic history`で確認できる。

```bash
# 最新スキーマを適用
uv run alembic upgrade head

# 1つ前のリビジョンへ戻す
uv run alembic downgrade -1
```

---

# 15. アーキテクチャ要件

基本的な依存方向は以下とする。

```text
Streamlit UI
     ↓
Service
     ↓
Domain
     ↓
Repository Interface
     ↓
Repository Implementation
     ↓
PostgreSQL
```

外部サービスについては、Provider等のInterfaceを介して依存を抽象化する。

```text
Recipe Service
     ↓
AIProvider
     ↑
 ┌───┴────┐
 │        │
Gemini   Fake
```

Domain層はInfrastructureの具体的な実装へ直接依存しない。

---

# 16. テスト要件

## 16.1 Unit Test

以下をUnit Test対象とする。

* Domain Model
* Feature Engineering
* Analyzer
* Health Score
* Recommendation
* Recipe
* Prompt Builder
* Nutrition Calculator
* AI Provider
* ML関連ロジック

## 16.2 Repository Test

RepositoryのCRUDおよびuser_id境界を検証する。

## 16.3 Integration Test

以下の処理を検証する。

* Health Data Flow
* Recipe Flow
* Authentication Flow
* user_idによるデータ分離
* AI Error / Retry
* Repository → Database
* トランザクション境界・Rollback(複数Repositoryにまたがる更新の部分的失敗時)

## 16.4 E2E Test

主要なユーザー操作を通したシステム全体の動作を検証する。

---

# 17. 非機能要件

## 17.1 開発環境

* Python 3.13
* uv
* Ruff
* mypy
* pytest
* pytest-cov
* GitHub Actions

## 17.2 コード品質

* 型安全性を重視する
* RuffによるLint / Formatを実施する
* mypyによる型チェックを実施する
* pytestによる自動テストを実施する

## 17.3 CI

Pull RequestおよびPush時に以下を自動実行する。

```text
Ruff
 ↓
Ruff Format Check
 ↓
mypy
 ↓
Alembic Migration(upgrade head)
 ↓
pytest
```

CIではPostgreSQLのサービスコンテナを起動して`DATABASE_URL`をそこへ向けるため、Migration Test・Integration Testも含めて実行する。

また、Weight領域の実データ蓄積状況(9.3.1の最低データ量)を確認し、基準を満たしていればML採用判断を実行する定期ワークフローを週1回(月曜06:00 JST)実行する。

## 17.4 セキュリティ

* API Keyをソースコードへ直接記述しない
* SecretsをGit管理しない
* `.env`をGit管理しない
* ユーザー間のデータアクセスを分離する
* AI APIへの入力データを適切に制御する

## 17.5 信頼性

* Database Transactionを適切に管理し、複数テーブルにまたがる更新の部分的失敗を防止する(Unit of Workによるトランザクション境界の一元管理)
* Exceptionを適切に処理する
* AI APIのTimeoutを設定する
* Retry対象を明確にする
* AI障害時のFallbackを用意する
* Loggingを実装する

## 17.6 性能

DBはリモート(Neon)であり、1回のDB往復に100ms前後かかる前提で設計する。

* Streamlitの再実行(ウィジェット操作)ごとに全データを取得し直さないよう、読み取り結果をキャッシュする。アプリ経由の書き込み後は、次の表示で必ず最新の内容を反映する
* 一覧表示で関連データを1件ずつ取得しない(N+1クエリを作らない)
* 複数件の一括登録(CSVインポート)は1トランザクションで行う

詳細はarchitecture.md 7.4節を参照。

---

# 18. Streamlit Dashboard

最終的にStreamlitによるWebアプリケーションとして提供する。

主な画面：

* ログイン(Google OAuth。初回ログイン時にUserを自動作成するため、別画面での新規登録は不要)
* Dashboard(ダッシュボード)
* 今日(1日分のP/D/C/Aを1画面で完結させるカード型UI。睡眠・体調・食事・運動・学習/PF開発/仕事・買い物メモの実績入力と、長期目標管理画面で登録したTaskの選択をここで行う。詳細は4.4節・4.5節参照)
* AIに質問(食事・運動・睡眠の記録についての質問に、グラフと根拠つきで答える。10.5節)
* 長期目標(Goal/Taskの一覧・追加・編集・ステータス変更、Taskのアーカイブ・削除)
* CSVインポート(食事・運動・睡眠・体重・体調・学習ログの一括登録。登録済みのログと内容が完全に一致する行は、同じCSVの二重取り込みとみなして取り込まない。有効な行は1トランザクションでまとめて保存する)
* AIレシピ(AI Recipe Generator)

ページ右上の「設定」から表示言語(日本語/英語)を切り替えられる(4.6節)。

Dashboardの上部には、昨夜の睡眠を伝える見出し(記録からコードで作る。AIは使わない)、24時間の帯(1日1行、18時から翌18時まで。睡眠・食事・運動を並べる)、健康スコア・期間内の睡眠・今日の計画の要約を置く。

その下に、選択した表示期間(直近7日/30日。既定は7日)について以下をグラフで表示する。日付の区切りはJST基準とする。グラフは横並びにせず、1行に1つずつ縦に配置する。

* 睡眠時間(起床した日に集計)・体調スコア(総合/朝/夜/メンタル/疲労/ストレス。行が項目、列が日のマス目に点数を色と数字で示し、高いほどつらい疲労・ストレスは色を分ける)
* カロリー・PFC
* 学習時間・作業時間(学習ログ + Task実績)
* 運動: 筋トレ種目別の最大重量の推移(表示期間内の記録日数が多い上位5種目。自重種目は除く)、有酸素運動時間(種目別の積み上げ)

カロリー・PFC・有酸素運動時間などY軸の上限を目安値で固定しているグラフは、上限を超える日がある場合、その値まで上限を自動で広げる(棒が描画領域からはみ出して見えなくなるのを防ぐため)。

> Health Score(8章)はダッシュボードに表示する。直近の記録が無い領域は「記録なし」とし、総合には仮の50点で入ることを画面に書く。Rule-based Recommendation(9章)の提案は「AIに質問」ページでのみ使う。

「今日」ページは、P/D/C/Aを「計画」「実績」「振り返り」「明日変えること」の4つのタブに分ける。日付の下にその日の24時間の帯を出し、18時を過ぎたか18時以降の記録があるときは「今夜」の行を足す(帯は18時で次の行に移るため)。

---

# 19. ML Pipeline

ML Pipelineは本プロジェクトの正式な開発対象とする。

以下を実装する。

```text
Dataset
 ↓
Data Quality Check
 ↓
Feature Dataset
 ↓
Baseline
 ↓
LightGBM
 ↓
Training
 ↓
Evaluation
 ↓
Prediction
 ↓
MLflow Tracking
 ↓
Experiment Comparison
```

ML Pipelineの開発後、Rule-based Baselineとの比較を行う。

MLモデルの製品採用については、以下を評価する。

* 予測性能
* Recommendation性能
* 汎化性能
* 過学習
* 実データでの性能
* 安定性
* 運用コスト
* Rule-basedとの比較

---

# 20. V1.0スコープ

V1.0では以下を開発対象とする。

* User Management
* Authentication
* Multi-user Data Isolation
* Health Data Management
* PostgreSQL Persistence
* Repository Pattern
* Feature Engineering
* Analysis
* Health Score
* Rule-based Recommendation
* AI Provider
* Gemini Integration
* AI Recipe Engine
* AIに質問(分析エージェント)
* Recipe History / Cache
* Streamlit Dashboard
* ML Pipeline
* LightGBM
* MLflow
* ML Evaluation
* Rule-based Baseline Comparison
* ML採用 / 限定採用 / 見送り判断
* ML Recommendation IntegrationまたはRule-based Fallback
* Unit / Integration / E2E Test
* CI
* Logging / Exception Handling

---

# 21. 将来拡張

V1.0完成後の拡張候補として以下を想定する。

* より高度なMLモデル
* 個人最適化
* 推薦精度向上
* モデル再学習
* Model Monitoring
* AIによる高度な健康分析
* より高度なレシピ最適化
* 外部健康データとの連携
* モバイル体験のさらなる改善(ログ入力画面はカード型UIへ移行済みだが、ダッシュボード等は未対応)
* API化
* 複数AI Provider対応
* 学習・PF開発・仕事の時間からのAI推定(記録の代わりにAIに時間を推定させる等)
* AI評価・採点機能(PDCA評価、100点満点採点等。「今日」ページのC/A記録を素材にAIへ評価させる運用)

ただし、これらはV1.0の必須要件には含めない。

---

# 22. 設計上の重要原則

本プロジェクトでは以下を基本原則とする。

1. **データを正しく蓄積することを最優先する**
2. **Deterministicな処理とAI/MLを分離する**
3. **Rule-based RecommendationをBaselineとして維持する**
4. **AI Providerを抽象化する**
5. **MLは実装・評価し、性能に基づいて採用判断する**
6. **MLを採用する場合でもFallbackを用意する**
7. **ユーザーデータを`user_id`によって明確に分離する**
8. **DomainとInfrastructureを分離する**
9. **複数Repositoryにまたがる更新はUnit of Workで一貫性を保証する**
10. **テスト可能な設計を優先する**
11. **CIを常にGreenに維持する**
