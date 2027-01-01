# Learning Hub

資格学習を一元管理する個人開発のWebアプリケーションです。教材の閲覧、計画、記録、演習を同じアプリで管理できます。

## 主な機能

- ユーザー登録・ログイン・設定
- 学習ダッシュボード、学習時間記録、タイマー
- TODO、学習計画、ノート
- Markdown教材・Mermaid図・確認テスト、進捗・成績管理

## 技術構成

| 項目 | 技術 |
| --- | --- |
| アプリ | Python / NiceGUI |
| データベース | SQLite (WAL) |
| 教材 | Markdown / YAML / Mermaid |
| デプロイ | Railway / Railpack / Volume |

```mermaid
flowchart LR
    Browser["ブラウザ"] --> App["NiceGUI / Python"]
    App --> DB[("SQLite / Volume")]
    App --> Note["Markdown教材"]
```

画面・セッション・DBアクセスを分離し、ユーザーごとの記録を user_id で管理します。教材の原本は note/ のMarkdownです。

## ローカル実行

```sh
python -m venv .venv
# Windows PowerShell: .venv/Scripts/Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python src/main.py
```

ブラウザで http://127.0.0.1:8080 を開きます。

## テスト

```sh
python -m unittest discover -s tests
```

## デプロイ・運用

Railwayでは永続VolumeにSQLiteとセッションデータを保存し、レプリカを1台にします。環境変数やバックアップ手順は [運用手順書](docs/運用手順書.md) を参照してください。

## セキュリティ

- パスワードはソルト付きPBKDF2-HMAC-SHA256で保存します。旧形式はログイン成功時に更新します。
- ログイン・登録にはプロセス内の試行回数制限を適用します。
- DB・秘密鍵・セッションファイルはGit管理対象外です。運用環境には強いランダムな秘密鍵を設定してください。
- 脆弱性を発見した場合は公開Issueに機密情報を記載せず、管理者へ連絡してください。

## 教材

個人学習用のノート・確認テストです。AWS公式ドキュメントなどの参照先は教材内に記載しています。AWS公式教材や公式試験問題ではありません。第三者のコンテンツは各権利者に帰属します。

ソースコードおよび教材の再利用条件は、別途ライセンスが明示されるまでは権利者の許可をご確認ください。
