@Library('DevOpsLib') _

import com.regeneron.radit.devops.*
import com.regeneron.radit.devops.Util

// Variables that must be defined for all applications
def ecrRepo             = 'pmpd/unsbiobank'
def deployableBranches  = ['development', 'master', 'staging']


def appImage, branchLabel, gitCommit, gitBranchTemp,
gitBranch, canDeployImage, ecrTags, jenkinsPipeline


def util         = new Util()

def ecrunsbiobank          = new ecrUtil()
def isImageBuilt = false

pipeline {
    agent {label 'devops-docker-build'}

    options {
        buildDiscarder(logRotator(numToKeepStr: '6'))
        office365ConnectorWebhooks([[
            name: 'unsbiobank Build',
                    startNotification: true,
            notifySuccess: true,
            notifyFailure: true,
            notifyBackToNormal: true,
            notifyRepeatedFailure: true,
            timeout: 300000,
                        url: 'https://regn.webhook.office.com/webhookb2/15abb7ec-524c-41bb-943f-331315718145@3e9aadf8-6a16-490f-8dcd-c68860caae0b/JenkinsCI/7a5ec6ab92ff442397595f288b8b9ac2/83ba8f4a-72dc-4ab2-b40b-a1f144b76cb8'

            ]]
        )
    }
    stages {
        stage('Build app') {
            steps {
                script {
                    gitCommit      = env.GIT_COMMIT.take(10) + '_' + env.BUILD_ID
                    gitBranch      = env.GIT_BRANCH - ~/.*\//
                    canDeployImage = deployableBranches.contains(gitBranch)
                    if (canDeployImage) {
                        ecrTags = ['unsbiobank', gitCommit, gitBranch]
                    } else {
                        ecrTags = ['unsbiobank', gitCommit]
                    }



                   withCredentials([
                       file(credentialsId: 'unsbiobank_Env', variable: 'ENV'),
                       //usernamePassword(credentialsId: 'pmpddataengcifs', passwordVariable: 'CifsPassword', usernameVariable: 'CifsUsername')
                       usernamePassword(credentialsId: 'ccmd-cifs-creds', passwordVariable: 'CIFS_PSW', usernameVariable: 'CIFS_USR')
                       ]){
                        sh """cat $ENV > .env"""
                        def schemaImage = docker.build("unsbiobank:initschema", "--pull --build-arg GITBRANCH=$gitBranch --build-arg CifsUsername=$CIFS_USR --build-arg CifsPassword='$CIFS_PSW' --target initschema -f Dockerfile .")

                        def testImage = docker.build("unsbiobank:test", "--pull --build-arg GITBRANCH=$gitBranch --build-arg CifsUsername=$CIFS_USR --build-arg CifsPassword='$CIFS_PSW' --target test -f Dockerfile .")

                        ecrunsbiobank.ecrBuildPublish ecrRepoName: ecrRepo, dockerfilePath: '.', tags: ecrTags + [gitBranch], dockerArgs: "--pull  --build-arg flask_env=staging --target deploy" //${gitBranch}
                        isImageBuilt = true
                        appImage    = "${ecrunsbiobank.ecrURI}:${gitCommit}"

                    }
                }
            }
        }
        stage('Docker Deploy') {
        when { expression { return (canDeployImage)} }
            steps {
                script {
                    print "*****build job: 'unsbiobank/manual_deploy', parameters: [string(name: 'GIT_COMMIT_HASH', value: ${gitCommit})]*****"
                    build job: 'unsbiobank/manual_deploy', parameters: [string(name: 'GIT_COMMIT_HASH', value: gitCommit), string(name: 'GIT_BRANCH', value: gitBranch)]

                }
            }
        }

    }
}
