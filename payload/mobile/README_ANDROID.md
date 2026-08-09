# Uso em Android e iPhone

A aplicação já é uma **PWA instalável**. Quando publicada por HTTPS, o usuário abre o endereço no Chrome/Edge/Safari e escolhe "Instalar aplicativo" ou "Adicionar à Tela de Início".

Isso é o caminho recomendado porque:

- o código fica centralizado no servidor;
- atualizações entram sem reinstalar celulares;
- Android, iPhone e Windows usam o mesmo sistema;
- permissões e auditoria continuam centralizadas.

## APK nativo

InstallForge gera instaladores Windows e não compila APK Android. Um APK real exigiria um contêiner móvel, como Capacitor, e o Android Studio/SDK. Como o portal depende do servidor, o APK seria apenas um invólucro para o mesmo endereço web. A PWA evita essa duplicação.
