---
material: AWS_SAA-C03
title: SAA-C03 確認テスト（サンプル）
shuffle: true
---

## ネットワークACLの評価順
<!-- id: q-nacl-order -->

ネットワークACL（NACL）の説明として正しいものはどれか。

- [ ] ステートフルで、応答トラフィックは自動的に許可される
- [ ] EC2インスタンスなどのリソース単位で適用される
- [x] 許可ルールと拒否ルールを設定でき、ルール番号の小さい順に評価される
- [ ] 許可ルールのみ設定できる

参照: [VPC内のファイアウォール](../AWS_SAA-C03.md#vpc内のファイアウォール)

<details>
<summary>解説</summary>

NACLはサブネット単位のステートレスなファイアウォールで、許可・拒否の両方を設定でき、ルール番号の小さい順に評価されます。
リソース単位・ステートフル・許可ルールのみ、はセキュリティグループの特徴です。

</details>

## 1つのAZにだけ保存するストレージクラス
<!-- id: q-s3-single-az -->

保存AZ数が **1** のS3ストレージクラスを**すべて**選べ。

- [x] S3 Express One Zone
- [ ] S3 Standard-IA
- [x] S3 One Zone-IA
- [ ] S3 Glacier Instant Retrieval

参照: [ストレージクラス](../AWS_SAA-C03.md#ストレージクラス)

<details>
<summary>解説</summary>

S3 Express One Zone と S3 One Zone-IA は1つのAZにだけ保存します。
Standard-IA や Glacier 系は3つ以上のAZに保存されます。

</details>

## VPCフローログで記録しないもの
<!-- id: q-flowlogs-payload -->

VPCフローログで**記録されない**ものはどれか。

- [ ] 送信元・宛先のIPアドレスとポート
- [ ] 通信が許可されたか拒否されたか（ACCEPT／REJECT）
- [x] パケットの中身（ペイロード）
- [ ] ENI単位のIPトラフィックのメタデータ

参照: [VPCフローログ](../AWS_SAA-C03.md#vpcフローログ)

<details>
<summary>解説</summary>

フローログはIPトラフィックのメタデータを記録する機能で、パケットの中身は記録しません。
配信先は CloudWatch Logs、S3、Firehose から選べます。

</details>
