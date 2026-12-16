// 관리자 화면이 쓰는 데이터 계층. 지금은 가짜 데이터만 연결되어 있습니다.
// Keycloak 배포 후: adminApiKeycloak.js를 추가하고 아래 한 줄만 바꿉니다.
import { adminApiMock } from "./adminApiMock.js";

export const adminApi = adminApiMock;
