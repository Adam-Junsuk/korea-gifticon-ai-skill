# 기프티쇼 비즈 쿠폰 발송 API

기프티쇼 비즈 블로그의 [API 연동 가이드](https://biz.giftishow.com/blog/gifticon-api-integration-guide)에 공개된 내용을 정리했다. 원문은 [연동규격서](https://biz.giftishow.com/fo_api/file/manual/download?fileTypeCd=API)이며, 다르면 규격서가 맞다.

- 주소: `POST https://bizapi.giftishow.com/bizApi/send`
- 형식: `application/x-www-form-urlencoded`

| 항목 | 뜻 | 누가 채우나 |
|---|---|---|
| `api_code` | 쿠폰 발송 요청. 항상 `0204` | 보관함 |
| `custom_auth_code` | 인증 Key | 보관함 |
| `custom_auth_token` | Token Key | 보관함 |
| `dev_yn` | 실제 발송은 `N` | 보관함 |
| `user_id` | 기프티쇼 비즈 아이디 | 보관함 |
| `goods_code` | 상품 코드 | 채팅에서 정함 |
| `tr_id` | 발송 건마다 다른 번호, 25자 이하 | 보관함 |
| `phone_no` | 받는 번호, `-` 없이 | 보관함 |
| `callback_no` | 보내는 번호, `-` 없이 | 보관함 |
| `mms_title` | 문자 제목, 10자 이내 권장 | 채팅에서 정함 |
| `mms_msg` | 문자 내용 | 채팅에서 양식을 정하고 보관함이 이름을 채움 |
| `gubun` | 문자로 바로 보내기는 `N` | 보관함 |

성공 응답 코드는 `0000`, 주문번호는 `orderNo`로 읽는다. 규격서 버전에 따라 다를 수 있으니 연결할 때 규격서와 맞춰 본다. 응답이 다르면 보관함은 "확인 필요"로 남기고 멈춘다.
