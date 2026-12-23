three.js r170 (MIT, LICENSE). 3D 인테리어(/interior/)와 로컬 AI(/ai/, ai-model.js)에서 씀.
addons/의 import ... from 'three'는 ../../three.module.min.js로 바꿔 둠: 페이지 보안 정책(script-src 'self')이 인라인 importmap을 막아서.
아바타(addons/loaders/GLTFLoader.js·utils/BufferGeometryUtils.js·utils/SkeletonUtils.js)도 같은 r170에서 가져와 같은 방식으로 바꿈.
