# AI Governance Control

[English](README.md) · **日本語**  |  [ローカルデモ](#ローカルデモを試す) · [適用される制御](#適用される制御) · [文書索引](docs/README.md)

**実験段階** · Python 3.11 以上 · `MANUAL_ONLY` · [MIT ライセンス](LICENSE)

テストに通った変更を、そのまま `main` に取り込んでよいでしょうか。AI Governance Control は、人や Codex、Claude Code が作った変更のレビューを支援します。タスクで変更範囲を定め、隔離環境での実行後に検証器が候補を照合し、最後に人がマージを判断します。

## 作業からレビューまで

![ローカルデモは検査結果の表示で終了。承認済みの Linux 実行では、成果物の回収と独立検証を経て、候補を PR の検査と人のレビューに進めます。](docs/diagrams/architecture.ja.svg)

[図のソース（Mermaid）](docs/diagrams/architecture.ja.mmd) · [アーキテクチャ仕様](docs/architecture/ARCHITECTURE.md) · [対応環境](docs/compatibility/matrix.md)

| やりたいこと | 最初に読む資料 |
| --- | --- |
| AI を起動せず、信頼できる変更を手元で検査する | [ローカルデモ](#ローカルデモを試す) |
| 承認を受けた登録済みコマンドをオフラインで実行する | [Linux コンテナの準備と復旧](docs/operations/APPROVED_CONTAINER_LOOP.md) |
| 外部ツールの利用や別のエージェントへの委譲について調べる | [設計段階の機能](docs/agent-workflows/README.ja.md) · [実装状況](docs/operations/PROJECT_STATE.md) |

## ローカルデモを試す

> [!IMPORTANT]
> **信頼できるコードだけ**を対象にしてください。デモは手元のマシンでコマンドを直接実行します。タスク定義の形式を検査しますが、`allowed_paths` と `prohibited_paths` によるパス制限は適用しません。

リポジトリのルートで Python 3.11 以上の仮想環境を有効にし、開発用パッケージを入れて環境を診断します。

```bash
python -m pip install -e ".[dev]"
python -m orchestrator.cli doctor
```

診断結果に `environment OK` と `MANUAL_ONLY` が表示されれば、**終了コード 2 は正常です**。この終了コードで処理が中断しないよう、次のデモは別に実行します。

```bash
python -m orchestrator.cli demo --task-file tasks/templates/basic-task.yaml --worktree .
```

[サンプルタスク](tasks/templates/basic-task.yaml)は現在の作業コピーで `pytest` を実行します。`=== Result: SUCCESS ===` が示すのは、手元の検査に合格したことまでです。署名付きの検証結果やマージ承認は発行されません。

[自分のリポジトリで試す](docs/getting-started.md) · [出力ファイルを必須にする例](tasks/templates/example-artifact-task.yaml)

## 適用される制御

| 段階 | 確認できることと制約 |
| --- | --- |
| **実行** | Linux ホスト上の Docker で、登録済みの作業をオフライン実行します。制御側がポリシー、台帳、承認を管理します。 |
| **回収** | `COLLECTED` は成果物を受け取った段階です。独立した検証器が、変更候補と作業コピーを照合します。 |
| **検証** | 差分全体の検証が必須のタスクは、現状では引き渡せません。アダプターは候補のコミットを自動作成しません。 |
| **人の判断** | 影響の大きい操作には人の承認が必要です。人が PR をレビューしてマージを判断します。自動デプロイは行いません。 |

## フォルダ案内

| 目的 | 関連ファイルと資料 |
| --- | --- |
| タスクを定義する | [テンプレート](tasks/) · [スキーマ](schemas/) · [実行プロファイル](config/) |
| 実行の流れを追う | [制御ロジック](orchestrator/core/) · [アダプター実装](orchestrator/adapters/) · [アダプター解説](docs/adapters/README.md) |
| 実装を検証する | [テスト](tests/) · [CI スクリプト](scripts/) · [アーキテクチャ](docs/architecture/) |
| 設計を調べる | [エージェントの利用例](docs/agent-workflows/README.ja.md) · [運用手順](docs/operations/) · [信頼境界](docs/security/) · [研究資料](docs/research/) |

[文書索引](docs/README.md) · [貢献ガイド](CONTRIBUTING.md) · [セキュリティ](SECURITY.md) · [名称変更の経緯](docs/operations/repository-url-migration.md)
