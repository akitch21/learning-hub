---
type: quiz
material: AWS_SAA-C03
title: AWS Certified Solutions Architect – Associate（SAA-C03）確認テスト
category: テスト
code: AWS_SAA-C03_OUTPUT
---

## セキュリティグループとNACL
<!-- id: q-sg-nacl -->

セキュリティグループの説明として正しいものはどれか。

1. ステートレスで、許可と拒否のルールを設定できる
2. ステートフルで、許可ルールのみ設定できる
3. サブネット単位で適用される

<details>
<summary>解答・解説</summary>

**解答：2**

> [!TIP]
> SGはステートフルで許可ルールのみ、NACLはステートレスで許可・拒否のルールを番号順に評価する。
> 参照: [VPC内のファイアウォール](AWS_SAA-C03.md#vpc内のファイアウォール)

</details>